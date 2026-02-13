import os
import re
import csv
import json
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from typing import Dict, List, Tuple, Optional


# ═══════════════════════════════════════════════════════════════
#  Модель правила
# ═══════════════════════════════════════════════════════════════

class SortRule:
    """Одно правило маршрутизации файла в подпапку."""

    MODES = ("contains", "starts", "ends", "regex")
    MODE_LABELS = {
        "contains": "содержит",
        "starts": "начинается с",
        "ends": "заканчивается на",
        "regex": "regex",
    }

    def __init__(self, mode: str, pattern: str, folder: str):
        self.mode = mode
        self.pattern = pattern
        self.folder = folder

    def matches(self, filename: str) -> bool:
        name = filename.lower()
        pat = self.pattern.lower()
        if self.mode == "contains":
            return pat in name
        elif self.mode == "starts":
            return name.startswith(pat)
        elif self.mode == "ends":
            stem = Path(name).stem
            return stem.endswith(pat)
        elif self.mode == "regex":
            try:
                return bool(re.search(self.pattern, filename))
            except re.error:
                return False
        return False

    def to_dict(self) -> dict:
        return {"mode": self.mode, "pattern": self.pattern, "folder": self.folder}

    @classmethod
    def from_dict(cls, d: dict) -> "SortRule":
        return cls(d["mode"], d["pattern"], d["folder"])


# ═══════════════════════════════════════════════════════════════
#  Редактор правил (GUI)
# ═══════════════════════════════════════════════════════════════

class RuleEditorDialog:
    """Окно для создания / редактирования списка правил + предпросмотр."""

    def __init__(self, parent: tk.Tk, pdf_names: List[str]):
        self.pdf_names = pdf_names
        self.rules: List[SortRule] = []
        self.default_folder = ""
        self.confirmed = False

        self.win = tk.Toplevel(parent)
        self.win.title("Правила распределения по папкам")
        self.win.geometry("820x620")
        self.win.resizable(True, True)
        self.win.grab_set()

        self._build_ui()
        self.win.wait_window()

    # ── Построение интерфейса ────────────────────────────────

    def _build_ui(self):
        # ---------- Верхняя панель: список правил ----------
        rules_frame = ttk.LabelFrame(self.win, text="Правила (проверяются сверху вниз)", padding=8)
        rules_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 2))

        cols = ("mode", "pattern", "folder")
        self.tree = ttk.Treeview(rules_frame, columns=cols, show="headings", height=6)
        self.tree.heading("mode", text="Условие")
        self.tree.heading("pattern", text="Паттерн")
        self.tree.heading("folder", text="Папка")
        self.tree.column("mode", width=140, anchor=tk.CENTER)
        self.tree.column("pattern", width=250)
        self.tree.column("folder", width=250)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        sb = ttk.Scrollbar(rules_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        # ---------- Кнопки управления правилами ----------
        btn_fr = ttk.Frame(self.win, padding=4)
        btn_fr.pack(fill=tk.X, padx=10)

        ttk.Button(btn_fr, text="➕ Добавить правило", command=self._add_rule).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_fr, text="✏️ Изменить", command=self._edit_rule).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_fr, text="🗑 Удалить", command=self._delete_rule).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_fr, text="⬆", width=3, command=self._move_up).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_fr, text="⬇", width=3, command=self._move_down).pack(side=tk.LEFT, padx=3)

        ttk.Separator(btn_fr, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(btn_fr, text="💾 Сохранить правила", command=self._save_rules).pack(side=tk.LEFT, padx=3)
        ttk.Button(btn_fr, text="📂 Загрузить правила", command=self._load_rules).pack(side=tk.LEFT, padx=3)

        # ---------- Папка по умолчанию ----------
        def_fr = ttk.Frame(self.win, padding=4)
        def_fr.pack(fill=tk.X, padx=10)

        ttk.Label(def_fr, text="Папка по умолчанию (если ни одно правило не сработало):").pack(side=tk.LEFT)
        self.default_var = tk.StringVar(value="_остальные")
        ttk.Entry(def_fr, textvariable=self.default_var, width=30).pack(side=tk.LEFT, padx=5)

        # ---------- Предпросмотр ----------
        preview_frame = ttk.LabelFrame(self.win, text="Предпросмотр распределения", padding=8)
        preview_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(2, 5))

        self.preview_tree = ttk.Treeview(preview_frame, columns=("target",), show="tree headings", height=8)
        self.preview_tree.heading("#0", text="Файл")
        self.preview_tree.heading("target", text="→ Папка")
        self.preview_tree.column("#0", width=380)
        self.preview_tree.column("target", width=300)
        self.preview_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        sb2 = ttk.Scrollbar(preview_frame, orient=tk.VERTICAL, command=self.preview_tree.yview)
        self.preview_tree.configure(yscrollcommand=sb2.set)
        sb2.pack(side=tk.RIGHT, fill=tk.Y)

        ttk.Button(self.win, text="🔄 Обновить предпросмотр", command=self._refresh_preview).pack(pady=2)

        # ---------- Подтверждение ----------
        bottom = ttk.Frame(self.win, padding=5)
        bottom.pack(fill=tk.X, padx=10, pady=(0, 10))

        ttk.Button(bottom, text="▶ Зашифровать", command=self._confirm).pack(side=tk.RIGHT, padx=5)
        ttk.Button(bottom, text="Отмена", command=self.win.destroy).pack(side=tk.RIGHT, padx=5)

    # ── Операции с правилами ─────────────────────────────────

    def _rebuild_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for r in self.rules:
            self.tree.insert(
                "", tk.END,
                values=(SortRule.MODE_LABELS.get(r.mode, r.mode), r.pattern, r.folder),
            )

    def _add_rule(self):
        rule = self._rule_dialog()
        if rule:
            self.rules.append(rule)
            self._rebuild_tree()

    def _edit_rule(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        rule = self._rule_dialog(self.rules[idx])
        if rule:
            self.rules[idx] = rule
            self._rebuild_tree()

    def _delete_rule(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        self.rules.pop(idx)
        self._rebuild_tree()

    def _move_up(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        if idx > 0:
            self.rules[idx - 1], self.rules[idx] = self.rules[idx], self.rules[idx - 1]
            self._rebuild_tree()

    def _move_down(self):
        sel = self.tree.selection()
        if not sel:
            return
        idx = self.tree.index(sel[0])
        if idx < len(self.rules) - 1:
            self.rules[idx], self.rules[idx + 1] = self.rules[idx + 1], self.rules[idx]
            self._rebuild_tree()

    # ── Диалог одного правила ────────────────────────────────

    def _rule_dialog(self, existing: Optional[SortRule] = None) -> Optional[SortRule]:
        dlg = tk.Toplevel(self.win)
        dlg.title("Правило")
        dlg.geometry("400x200")
        dlg.resizable(False, False)
        dlg.grab_set()

        result: dict = {"rule": None}

        ttk.Label(dlg, text="Условие:").grid(row=0, column=0, padx=10, pady=8, sticky=tk.W)
        mode_var = tk.StringVar(value=existing.mode if existing else "contains")
        mode_cb = ttk.Combobox(
            dlg, textvariable=mode_var, state="readonly", width=20,
            values=list(SortRule.MODES),
        )
        mode_cb.grid(row=0, column=1, padx=10, pady=8)

        ttk.Label(dlg, text="Паттерн:").grid(row=1, column=0, padx=10, pady=8, sticky=tk.W)
        pat_var = tk.StringVar(value=existing.pattern if existing else "")
        ttk.Entry(dlg, textvariable=pat_var, width=25).grid(row=1, column=1, padx=10, pady=8)

        ttk.Label(dlg, text="Папка:").grid(row=2, column=0, padx=10, pady=8, sticky=tk.W)
        fld_var = tk.StringVar(value=existing.folder if existing else "")
        ttk.Entry(dlg, textvariable=fld_var, width=25).grid(row=2, column=1, padx=10, pady=8)

        def ok():
            if not pat_var.get().strip() or not fld_var.get().strip():
                messagebox.showwarning("Внимание", "Заполните все поля", parent=dlg)
                return
            result["rule"] = SortRule(mode_var.get(), pat_var.get().strip(), fld_var.get().strip())
            dlg.destroy()

        btn_fr = ttk.Frame(dlg)
        btn_fr.grid(row=3, column=0, columnspan=2, pady=10)
        ttk.Button(btn_fr, text="OK", command=ok).pack(side=tk.LEFT, padx=10)
        ttk.Button(btn_fr, text="Отмена", command=dlg.destroy).pack(side=tk.LEFT, padx=10)

        dlg.wait_window()
        return result["rule"]

    # ── Предпросмотр ─────────────────────────────────────────

    def resolve_folder(self, filename: str) -> str:
        for rule in self.rules:
            if rule.matches(filename):
                return rule.folder
        return self.default_var.get() or "(корень)"

    def _refresh_preview(self):
        for item in self.preview_tree.get_children():
            self.preview_tree.delete(item)
        for name in sorted(self.pdf_names):
            folder = self.resolve_folder(name)
            self.preview_tree.insert("", tk.END, text=name, values=(folder,))

    # ── Сохранение / Загрузка правил ─────────────────────────

    def _save_rules(self):
        path = filedialog.asksaveasfilename(
            title="Сохранить правила",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
            parent=self.win,
        )
        if not path:
            return
        data = {
            "default_folder": self.default_var.get(),
            "rules": [r.to_dict() for r in self.rules],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        messagebox.showinfo("Сохранено", f"Правила сохранены в:\n{path}", parent=self.win)

    def _load_rules(self):
        path = filedialog.askopenfilename(
            title="Загрузить правила",
            filetypes=[("JSON", "*.json")],
            parent=self.win,
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.rules = [SortRule.from_dict(d) for d in data.get("rules", [])]
            self.default_var.set(data.get("default_folder", "_остальные"))
            self._rebuild_tree()
            messagebox.showinfo("Загружено", f"Загружено правил: {len(self.rules)}", parent=self.win)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e), parent=self.win)

    # ── Подтверждение ────────────────────────────────────────

    def _confirm(self):
        if not self.rules and not self.default_var.get():
            messagebox.showwarning(
                "Внимание",
                "Добавьте хотя бы одно правило или укажите папку по умолчанию",
                parent=self.win,
            )
            return
        self.default_folder = self.default_var.get()
        self.confirmed = True
        self.win.destroy()


# ═══════════════════════════════════════════════════════════════
#  Основной класс
# ═══════════════════════════════════════════════════════════════

class PDFPasswordProtector:
    """Вариант 2: Распределение через GUI-правила по паттернам имён."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()

    def select_folder(self) -> str:
        return filedialog.askdirectory(
            title="Выберите папку с PDF-файлами",
            initialdir=os.path.expanduser("~"),
        )

    def select_password_file(self) -> str:
        return filedialog.askopenfilename(
            title="Выберите CSV с паролями",
            filetypes=[("CSV файлы", "*.csv"), ("Все файлы", "*.*")],
            initialdir=os.path.expanduser("~"),
        )

    def load_passwords(self, filepath: str) -> Dict[str, str]:
        """Формат CSV: имя_файла, пароль (две колонки)."""
        passwords: Dict[str, str] = {}
        try:
            with open(filepath, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                next(reader, None)
                for row in reader:
                    if len(row) >= 2:
                        fn = row[0].strip()
                        pw = row[1].strip()
                        if fn and pw:
                            passwords[fn] = pw
            return passwords
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка чтения CSV:\n{e}")
            return {}

    def encrypt_pdfs(
        self,
        folder: str,
        passwords: Dict[str, str],
        editor: RuleEditorDialog,
    ) -> Tuple[int, int, List[str]]:
        folder_path = Path(folder)
        pdf_files = list(folder_path.glob("*.pdf"))

        if not pdf_files:
            messagebox.showinfo("Информация", "PDF-файлов не найдено")
            return 0, 0, []

        encrypted_root = folder_path / "encrypted_pdfs"
        encrypted_root.mkdir(exist_ok=True)

        success_count = 0
        errors: List[str] = []

        progress_win = tk.Toplevel()
        progress_win.title("Шифрование PDF")
        progress_win.geometry("450x150")
        progress_win.resizable(False, False)

        label = tk.Label(progress_win, text="Начинаю…", wraplength=420)
        label.pack(pady=10)

        bar = ttk.Progressbar(progress_win, length=400, mode="determinate")
        bar.pack(pady=10)
        bar["maximum"] = len(pdf_files)

        for i, pdf_path in enumerate(pdf_files):
            label.config(text=f"Обработка: {pdf_path.name}")
            bar["value"] = i
            progress_win.update()

            password = passwords.get(pdf_path.name)
            if not password:
                errors.append(f"{pdf_path.name}: пароль не найден")
                continue

            try:
                reader = PdfReader(pdf_path)
                if reader.is_encrypted:
                    errors.append(f"{pdf_path.name}: уже зашифрован")
                    continue

                writer = PdfWriter()
                for page in reader.pages:
                    writer.add_page(page)
                writer.encrypt(password, algorithm="RC4-128")

                # Определяем папку через правила
                target_subfolder = editor.resolve_folder(pdf_path.name)
                if target_subfolder and target_subfolder != "(корень)":
                    target_dir = encrypted_root / target_subfolder
                    target_dir.mkdir(parents=True, exist_ok=True)
                else:
                    target_dir = encrypted_root

                with open(target_dir / pdf_path.name, "wb") as f:
                    writer.write(f)

                success_count += 1

            except Exception as e:
                errors.append(f"{pdf_path.name}: {e}")

        bar["value"] = len(pdf_files)
        progress_win.destroy()

        return success_count, len(pdf_files), errors

    def run(self):
        folder = self.select_folder()
        if not folder:
            return

        pwd_file = self.select_password_file()
        if not pwd_file:
            return

        passwords = self.load_passwords(pwd_file)
        if not passwords:
            messagebox.showwarning("Внимание", "Файл паролей пуст")
            return

        # Собираем имена PDF для предпросмотра
        pdf_names = [p.name for p in Path(folder).glob("*.pdf")]
        if not pdf_names:
            messagebox.showinfo("Информация", "PDF-файлов не найдено")
            return

        # Открываем редактор правил
        editor = RuleEditorDialog(self.root, pdf_names)
        if not editor.confirmed:
            messagebox.showinfo("Отмена", "Операция отменена")
            return

        success, total, errors = self.encrypt_pdfs(folder, passwords, editor)

        report = (
            f"Обработано: {total}\n"
            f"Зашифровано: {success}\n"
            f"Ошибок: {len(errors)}"
        )
        if errors:
            report += "\n\nОшибки:\n" + "\n".join(errors[:15])
            if len(errors) > 15:
                report += f"\n…и ещё {len(errors) - 15}"

        messagebox.showinfo("Готово", report)
        messagebox.showinfo(
            "Результат",
            f"Файлы в:\n{os.path.join(folder, 'encrypted_pdfs')}",
        )


def main():
    try:
        import pypdf  # noqa: F401
    except ImportError:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Ошибка", "Установите pypdf:\npip install pypdf")
        return

    app = PDFPasswordProtector()
    app.run()


if __name__ == "__main__":
    main()