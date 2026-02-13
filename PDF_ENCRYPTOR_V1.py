import os
import csv
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from typing import Dict


class PDFPasswordProtector:
    """Класс для шифрования PDF-файлов индивидуальными паролями"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()  # Скрываем основное окно Tkinter

    def select_folder(self) -> str:
        """Открывает диалог выбора папки"""
        folder = filedialog.askdirectory(
            title="Выберите папку с PDF-файлами",
            initialdir=os.path.expanduser("~")
        )
        return folder

    def select_password_file(self) -> str:
        """Открывает диалог выбора файла с паролями"""
        file = filedialog.askopenfilename(
            title="Выберите файл с паролями (CSV)",
            filetypes=[("CSV файлы", "*.csv"), ("Все файлы", "*.*")],
            initialdir=os.path.expanduser("~")
        )
        return file

    def load_passwords(self, filepath: str) -> Dict[str, str]:
        """
        Загружает сопоставление файлов и паролей из CSV-файла.
        Формат CSV: имя_файла,пароль
        Пример строки: паспорт_123.pdf,1234567890
        """
        passwords = {}
        try:
            with open(filepath, 'r', encoding='utf-8-sig') as f:  # поддержка BOM
                reader = csv.reader(f)
                next(reader, None)  # Пропускаем заголовок, если есть
                for row in reader:
                    if len(row) >= 2:
                        filename = row[0].strip()
                        password = row[1].strip()
                        if filename and password:
                            passwords[filename] = password
            return passwords
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось загрузить файл паролей:\n{str(e)}")
            return {}

    def encrypt_pdfs(self, folder: str, passwords: Dict[str, str]) -> tuple[int, int, list]:
        """
        Шифрует все PDF-файлы в папке индивидуальными паролями.
        Возвращает: (успешно, всего, ошибки)
        """
        folder_path = Path(folder)
        pdf_files = list(folder_path.glob("*.pdf"))

        if not pdf_files:
            messagebox.showinfo("Информация", "В папке не найдено PDF-файлов")
            return 0, 0, []

        # Создаём папку для зашифрованных файлов
        encrypted_folder = folder_path / "encrypted_pdfs"
        encrypted_folder.mkdir(exist_ok=True)

        success_count = 0
        errors = []

        # Создаём прогресс-окно
        progress_win = tk.Toplevel()
        progress_win.title("Шифрование PDF")
        progress_win.geometry("400x150")
        progress_win.resizable(False, False)

        label = tk.Label(progress_win, text="Начинаю шифрование...", wraplength=380)
        label.pack(pady=10)

        progress = ttk.Progressbar(progress_win, length=350, mode='determinate')
        progress.pack(pady=10)

        progress['maximum'] = len(pdf_files)

        for i, pdf_path in enumerate(pdf_files):
            # Обновляем интерфейс
            label.config(text=f"Обработка: {pdf_path.name}")
            progress['value'] = i
            progress_win.update()

            try:
                # Ищем пароль по имени файла (точное совпадение)
                password = passwords.get(pdf_path.name)
                if not password:
                    errors.append(f"{pdf_path.name}: пароль не найден в файле")
                    continue

                # Проверяем, не зашифрован ли файл уже
                reader = PdfReader(pdf_path)
                if reader.is_encrypted:
                    errors.append(f"{pdf_path.name}: файл уже зашифрован")
                    continue

                # Создаём зашифрованную копию
                writer = PdfWriter()
                for page in reader.pages:
                    writer.add_page(page)

                # Шифруем с использованием RC4-128 (менее безопасно, но не требует cryptography)
                writer.encrypt(password, algorithm="RC4-128")

                # Сохраняем в отдельную папку
                output_path = encrypted_folder / pdf_path.name
                with open(output_path, "wb") as f:
                    writer.write(f)

                success_count += 1

            except Exception as e:
                errors.append(f"{pdf_path.name}: {str(e)}")

        progress['value'] = len(pdf_files)
        progress_win.destroy()

        return success_count, len(pdf_files), errors

    def run(self):
        """Основной рабочий процесс"""
        # Шаг 1: Выбор папки с PDF
        folder = self.select_folder()
        if not folder:
            messagebox.showinfo("Отмена", "Выбор папки отменён")
            return

        # Шаг 2: Выбор файла с паролями
        pwd_file = self.select_password_file()
        if not pwd_file:
            messagebox.showinfo("Отмена", "Выбор файла паролей отменён")
            return

        # Шаг 3: Загрузка паролей
        passwords = self.load_passwords(pwd_file)
        if not passwords:
            messagebox.showwarning("Внимание", "Файл паролей пуст или не содержит валидных записей")
            return

        # Шаг 4: Шифрование
        success, total, errors = self.encrypt_pdfs(folder, passwords)

        # Шаг 5: Итоговый отчёт
        report = f"Обработано файлов: {total}\nУспешно зашифровано: {success}\nОшибок: {len(errors)}"

        if errors:
            report += "\n\nОшибки:\n" + "\n".join(errors[:10])  # Показываем первые 10 ошибок
            if len(errors) > 10:
                report += f"\n... и ещё {len(errors) - 10} ошибок"

        messagebox.showinfo("Готово!", report)
        messagebox.showinfo("Результат",
                            f"Зашифрованные файлы сохранены в папке:\n{os.path.join(folder, 'encrypted_pdfs')}")


def main():
    # Проверка наличия необходимых библиотек
    try:
        import pypdf  # type: ignore
    except ImportError:
        messagebox.showerror(
            "Ошибка",
            "Не установлена библиотека pypdf!\n\n"
            "Установите командой:\npip install pypdf"
        )
        return

    protector = PDFPasswordProtector()
    protector.run()


if __name__ == "__main__":
    main()