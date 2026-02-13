import os
import csv
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from typing import Dict, Tuple, List


class PDFPasswordProtector:
    """
    Вариант 1: Папка для каждого файла задаётся третьей колонкой CSV.
    Формат CSV: имя_файла, пароль, папка (опционально)
    """

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()

    # ── Диалоги ──────────────────────────────────────────────

    def select_folder(self) -> str:
        return filedialog.askdirectory(
            title="Выберите папку с PDF-файлами",
            initialdir=os.path.expanduser("~"),
        )

    def select_password_file(self) -> str:
        return filedialog.askopenfilename(
            title="Выберите файл с паролями (CSV)",
            filetypes=[("CSV файлы", "*.csv"), ("Все файлы", "*.*")],
            initialdir=os.path.expanduser("~"),
        )

    # ── Загрузка CSV ─────────────────────────────────────────

    def load_passwords(self, filepath: str) -> Dict[str, dict]:
        """
        Возвращает словарь:
        {
            "file.pdf": {"password": "123", "folder": "Клиент_А"},
            ...
        }
        Если третья колонка отсутствует — folder = "" (корень).
        """
        records: Dict[str, dict] = {}
        try:
            with open(filepath, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                next(reader, None)  # пропуск заголовка
                for row in reader:
                    if len(row) < 2:
                        continue
                    filename = row[0].strip()
                    password = row[1].strip()
                    folder = row[2].strip() if len(row) >= 3 else ""
                    if filename and password:
                        records[filename] = {
                            "password": password,
                            "folder": folder,
                        }
            return records
        except Exception as e:
            messagebox.showerror(
                "Ошибка", f"Не удалось загрузить файл паролей:\n{e}"
            )
            return {}

    # ── Предпросмотр распределения ───────────────────────────

    def preview_distribution(
        self, folder: str, records: Dict[str, dict]
    ) -> bool:
        """
        Показывает окно с деревом папок → файлов.
        Пользователь подтверждает или отменяет.
        """
        folder_path = Path(folder)
        pdf_names = {p.name for p in folder_path.glob("*.pdf")}

        # Группируем
        tree_data: Dict[str, List[str]] = {}
        missing_pdf = []
        missing_pwd = []

        for name in sorted(pdf_names):
            rec = records.get(name)
            if rec is None:
                missing_pwd.append(name)
                continue
            subfolder = rec["folder"] or "(корень)"
            tree_data.setdefault(subfolder, []).append(name)

        for name in records:
            if name not in pdf_names:
                missing_pdf.append(name)

        # ── GUI ──
        win = tk.Toplevel()
        win.title("Предпросмотр распределения")
        win.geometry("620x500")
        win.resizable(True, True)
        win.grab_set()

        result = {"confirmed": False}

        frame = ttk.Frame(win, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        tree = ttk.Treeview(frame, columns=("files",), show="tree")
        tree.heading("#0", text="Папка / Файл")
        tree.column("#0", width=580)

        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)

        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        for subfolder in sorted(tree_data):
            node = tree.insert("", tk.END, text=f"📁 {subfolder}", open=True)
            for fname in tree_data[subfolder]:
                tree.insert(node, tk.END, text=f"   📄 {fname}")

        if missing_pwd:
            node = tree.insert(
                "", tk.END, text="⚠️ Нет пароля (пропущены)", open=False
            )
            for fname in missing_pwd:
                tree.insert(node, tk.END, text=f"   {fname}")

        if missing_pdf:
            node = tree.insert(
                "", tk.END, text="⚠️ PDF не найден на диске", open=False
            )
            for fname in missing_pdf:
                tree.insert(node, tk.END, text=f"   {fname}")

        # Кнопки
        btn_frame = ttk.Frame(win, padding=5)
        btn_frame.pack(fill=tk.X)

        info_label = ttk.Label(
            btn_frame,
            text=f"Файлов к шифрованию: {sum(len(v) for v in tree_data.values())}  |  "
            f"Папок: {len(tree_data)}",
        )
        info_label.pack(side=tk.LEFT, padx=10)

        def on_ok():
            result["confirmed"] = True
            win.destroy()

        def on_cancel():
            win.destroy()

        ttk.Button(btn_frame, text="▶ Зашифровать", command=on_ok).pack(
            side=tk.RIGHT, padx=5
        )
        ttk.Button(btn_frame, text="Отмена", command=on_cancel).pack(
            side=tk.RIGHT, padx=5
        )

        win.wait_window()
        return result["confirmed"]

    # ── Шифрование ───────────────────────────────────────────

    def encrypt_pdfs(
        self, folder: str, records: Dict[str, dict]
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

        # Прогресс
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

            rec = records.get(pdf_path.name)
            if not rec:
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
                writer.encrypt(rec["password"], algorithm="RC4-128")

                # Определяем целевую подпапку
                subfolder = rec["folder"]
                if subfolder:
                    target_dir = encrypted_root / subfolder
                    target_dir.mkdir(parents=True, exist_ok=True)
                else:
                    target_dir = encrypted_root

                output_path = target_dir / pdf_path.name
                with open(output_path, "wb") as f:
                    writer.write(f)

                success_count += 1

            except Exception as e:
                errors.append(f"{pdf_path.name}: {e}")

        bar["value"] = len(pdf_files)
        progress_win.destroy()

        return success_count, len(pdf_files), errors

    # ── Главный поток ────────────────────────────────────────

    def run(self):
        folder = self.select_folder()
        if not folder:
            return

        pwd_file = self.select_password_file()
        if not pwd_file:
            return

        records = self.load_passwords(pwd_file)
        if not records:
            messagebox.showwarning(
                "Внимание", "Файл паролей пуст или повреждён"
            )
            return

        # Предпросмотр
        if not self.preview_distribution(folder, records):
            messagebox.showinfo("Отмена", "Операция отменена пользователем")
            return

        success, total, errors = self.encrypt_pdfs(folder, records)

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
            f"Файлы сохранены в:\n"
            if "encrypted_root" in dir()
            else f"Файлы сохранены в:\n{os.path.join(folder, 'encrypted_pdfs')}",
        )


def main():
    try:
        import pypdf  # noqa: F401
    except ImportError:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Ошибка",
            "Не установлена библиотека pypdf!\n\npip install pypdf",
        )
        return

    app = PDFPasswordProtector()
    app.run()


if __name__ == "__main__":
    main()