import tkinter as tk
from tkinter import filedialog, messagebox, ttk, scrolledtext
import asyncio
import pandas as pd
import os
import time
import json
import datetime
import random
from telethon.sync import TelegramClient
from telethon.errors import FloodWaitError, SessionPasswordNeededError, PhoneNumberInvalidError
from telethon import functions, types
import threading
import logging
import shutil
import queue
import traceback
from dataclasses import dataclass
from typing import List, Dict, Tuple, Optional
import sys

# Настройка расширенного логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("app.log", encoding='utf-8'),
        logging.FileHandler("errors.log", encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)


@dataclass
class CheckResult:
    username: str
    has_common_chats: str
    common_chats_count: int
    status: str
    details: str
    timestamp: datetime.datetime


class TelegramCheckerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Telegram Username Checker Pro")
        self.root.geometry("900x800")
        self.root.configure(bg='#2b2b2b')

        # Переменные состояния
        self.sessions = []
        self.usernames = []
        self.results = []
        self.stop_flag = False
        self.pause_flag = False
        self.active_workers = 0
        self.start_time = None

        # Очереди для межпоточного взаимодействия
        self.log_queue = queue.Queue()
        self.result_queue = queue.Queue()

        # Статистика
        self.stats = {
            'checked': 0,
            'success': 0,
            'errors': 0,
            'common_chats_found': 0,
            'total_common_chats': 0
        }

        self.setup_ui()
        self.setup_logging()
        self.update_gui_loop()

    def setup_ui(self):
        """Создание улучшенного интерфейса"""
        # Стили
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Custom.TFrame', background='#2b2b2b')
        style.configure('Custom.TLabel', background='#2b2b2b', foreground='white')
        style.configure('Custom.TButton', background='#404040', foreground='white')
        style.configure('Custom.TEntry', fieldbackground='#404040', foreground='white')
        style.configure('Success.TLabel', background='#2b2b2b', foreground='#00ff00')
        style.configure('Error.TLabel', background='#2b2b2b', foreground='#ff0000')
        style.configure('Warning.TLabel', background='#2b2b2b', foreground='#ffff00')

        # Главный фрейм
        main_frame = ttk.Frame(self.root, style='Custom.TFrame')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Верхняя панель управления
        control_frame = ttk.Frame(main_frame, style='Custom.TFrame')
        control_frame.pack(fill=tk.X, pady=5)

        # Кнопки загрузки
        load_frame = ttk.Frame(control_frame, style='Custom.TFrame')
        load_frame.pack(fill=tk.X, pady=5)

        ttk.Button(load_frame, text="📂 Загрузить usernames.txt",
                   command=self.load_usernames, style='Custom.TButton').pack(side=tk.LEFT, padx=2)
        ttk.Button(load_frame, text="👤 Загрузить сессии",
                   command=self.load_sessions, style='Custom.TButton').pack(side=tk.LEFT, padx=2)

        # Кнопки управления
        manage_frame = ttk.Frame(control_frame, style='Custom.TFrame')
        manage_frame.pack(fill=tk.X, pady=5)

        ttk.Button(manage_frame, text="▶️ Начать проверку",
                   command=self.start_checking, style='Custom.TButton').pack(side=tk.LEFT, padx=2)
        ttk.Button(manage_frame, text="⏸️ Пауза",
                   command=self.toggle_pause, style='Custom.TButton').pack(side=tk.LEFT, padx=2)
        ttk.Button(manage_frame, text="⏹️ Остановить",
                   command=self.stop_checking, style='Custom.TButton').pack(side=tk.LEFT, padx=2)
        ttk.Button(manage_frame, text="🔄 Повторить ошибки",
                   command=self.retry_errors, style='Custom.TButton').pack(side=tk.LEFT, padx=2)

        # Настройки потоков
        settings_frame = ttk.Frame(control_frame, style='Custom.TFrame')
        settings_frame.pack(fill=tk.X, pady=5)

        ttk.Label(settings_frame, text="Параллельных потоков:", style='Custom.TLabel').pack(side=tk.LEFT)
        self.parallel_entry = ttk.Entry(settings_frame, width=5, style='Custom.TEntry')
        self.parallel_entry.insert(0, "3")
        self.parallel_entry.pack(side=tk.LEFT, padx=5)

        # Статистика в реальном времени
        stats_frame = ttk.Frame(control_frame, style='Custom.TFrame')
        stats_frame.pack(fill=tk.X, pady=5)

        self.stats_labels = {}
        stats_data = [
            ('checked', 'Проверено: 0'),
            ('success', 'Успешно: 0'),
            ('errors', 'Ошибки: 0'),
            ('common_chats', 'Общие чаты: 0'),
            ('active_workers', 'Активных потоков: 0')
        ]

        for key, text in stats_data:
            label = ttk.Label(stats_frame, text=text, style='Custom.TLabel')
            label.pack(side=tk.LEFT, padx=10)
            self.stats_labels[key] = label

        # Время выполнения
        self.time_label = ttk.Label(stats_frame, text="Время: 00:00:00", style='Custom.TLabel')
        self.time_label.pack(side=tk.RIGHT)

        # Таблица результатов
        table_frame = ttk.Frame(main_frame, style='Custom.TFrame')
        table_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        columns = ("Username", "Общие группы", "Количество", "Статус", "Время")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=12)

        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=120)

        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Лог с цветовым выделением
        log_frame = ttk.Frame(main_frame, style='Custom.TFrame')
        log_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        ttk.Label(log_frame, text="Лог выполнения:", style='Custom.TLabel').pack(anchor=tk.W)

        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=15,
            bg='#1e1e1e',
            fg='white',
            insertbackground='white'
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.log_text.tag_config('SUCCESS', foreground='#00ff00')
        self.log_text.tag_config('ERROR', foreground='#ff0000')
        self.log_text.tag_config('WARNING', foreground='#ffff00')
        self.log_text.tag_config('INFO', foreground='#ffffff')

        # Кнопки управления логом
        log_buttons_frame = ttk.Frame(log_frame, style='Custom.TFrame')
        log_buttons_frame.pack(fill=tk.X, pady=2)

        ttk.Button(log_buttons_frame, text="🧹 Очистить лог",
                   command=self.clear_log, style='Custom.TButton').pack(side=tk.LEFT, padx=2)
        ttk.Button(log_buttons_frame, text="📋 Скопировать лог",
                   command=self.copy_log_to_clipboard, style='Custom.TButton').pack(side=tk.LEFT, padx=2)
        ttk.Button(log_buttons_frame, text="💾 Сохранить в Excel",
                   command=self.save_to_excel, style='Custom.TButton').pack(side=tk.LEFT, padx=2)

    def setup_logging(self):
        """Настройка кастомного обработчика логов"""
        self.log_handler = QueueHandler(self.log_queue)
        self.log_handler.setFormatter(
            logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        )
        logging.getLogger().addHandler(self.log_handler)
        logging.getLogger().setLevel(logging.INFO)

    def update_gui_loop(self):
        """Цикл обновления GUI из основного потока"""
        # Обработка логов
        while not self.log_queue.empty():
            try:
                record = self.log_queue.get_nowait()
                self.add_log_message(record)
            except queue.Empty:
                break

        # Обработка результатов
        while not self.result_queue.empty():
            try:
                result = self.result_queue.get_nowait()
                self.add_result(result)
            except queue.Empty:
                break

        # Обновление статистики
        self.update_stats()

        # Планируем следующее обновление
        self.root.after(100, self.update_gui_loop)

    def add_log_message(self, record):
        """Добавление сообщения в лог с цветовым выделением"""
        self.log_text.config(state=tk.NORMAL)

        # Определяем тег по уровню логирования
        level_tag = 'INFO'
        if record.levelno >= logging.ERROR:
            level_tag = 'ERROR'
        elif record.levelno >= logging.WARNING:
            level_tag = 'WARNING'
        elif record.levelno >= logging.INFO:
            level_tag = 'SUCCESS'

        # Форматируем сообщение
        message = self.log_handler.format(record) + '\n'

        # Добавляем с тегом
        self.log_text.insert(tk.END, message, level_tag)
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def add_result(self, result: CheckResult):
        """Добавление результата в таблицу"""
        self.tree.insert("", "end", values=(
            result.username,
            result.has_common_chats,
            result.common_chats_count,
            result.status,
            result.timestamp.strftime("%H:%M:%S")
        ))

        # Автосохранение каждые 10 результатов
        if len(self.results) % 10 == 0:
            self.auto_save()

    def update_stats(self):
        """Обновление статистики в реальном времени"""
        self.stats_labels['checked'].config(text=f"Проверено: {self.stats['checked']}")
        self.stats_labels['success'].config(text=f"Успешно: {self.stats['success']}")
        self.stats_labels['errors'].config(text=f"Ошибки: {self.stats['errors']}")
        self.stats_labels['common_chats'].config(text=f"Общие чаты: {self.stats['common_chats_found']}")
        self.stats_labels['active_workers'].config(text=f"Активных потоков: {self.active_workers}")

        # Обновление времени выполнения
        if self.start_time:
            elapsed = datetime.datetime.now() - self.start_time
            self.time_label.config(text=f"Время: {str(elapsed).split('.')[0]}")

    def load_usernames(self):
        """Загрузка юзернеймов из файла"""
        path = filedialog.askopenfilename(
            title="Выберите файл с юзернеймами",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self.usernames = [line.strip() for line in f if line.strip()]

                logging.info(f"✅ Загружено {len(self.usernames)} юзернеймов из {path}")
                messagebox.showinfo("Успех", f"Загружено {len(self.usernames)} юзернеймов")

            except Exception as e:
                logging.error(f"❌ Ошибка загрузки юзернеймов: {e}")
                messagebox.showerror("Ошибка", f"Не удалось загрузить файл: {e}")

    def load_sessions(self):
        """Загрузка сессий Telegram"""
        folder = filedialog.askdirectory(title="Выберите папку с сессиями")
        if not folder:
            return

        try:
            session_files = []
            for file in os.listdir(folder):
                if file.endswith(".session"):
                    session_path = os.path.join(folder, file)
                    json_path = os.path.splitext(session_path)[0] + ".json"

                    if os.path.exists(json_path):
                        session_files.append((session_path, json_path))

            self.sessions = session_files
            logging.info(f"✅ Загружено {len(self.sessions)} сессий")
            messagebox.showinfo("Успех", f"Загружено {len(self.sessions)} сессий")

        except Exception as e:
            logging.error(f"❌ Ошибка загрузки сессий: {e}")
            messagebox.showerror("Ошибка", f"Не удалось загрузить сессии: {e}")

    def start_checking(self):
        """Запуск проверки"""
        if not self.sessions:
            messagebox.showwarning("Предупреждение", "Сначала загрузите сессии")
            return

        if not self.usernames:
            messagebox.showwarning("Предупреждение", "Сначала загрузите юзернеймы")
            return

        # Сброс состояния
        self.stop_flag = False
        self.pause_flag = False
        self.start_time = datetime.datetime.now()
        self.stats = {k: 0 for k in self.stats.keys()}

        # Очистка таблицы
        for item in self.tree.get_children():
            self.tree.delete(item)

        logging.info("🚀 Запуск проверки...")

        # Запуск в отдельном потоке
        threading.Thread(target=self.run_async_check, daemon=True).start()

    def run_async_check(self):
        """Запуск асинхронной проверки в отдельном потоке"""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            try:
                parallel = max(1, int(self.parallel_entry.get()))
            except ValueError:
                parallel = 3
                logging.warning("⚠️ Некорректное значение потоков, используем 3")

            loop.run_until_complete(self.check_usernames_async(parallel))
            loop.close()

        except Exception as e:
            logging.error(f"❌ Критическая ошибка при проверке: {e}")
            logging.error(traceback.format_exc())

    async def check_usernames_async(self, parallel_workers: int):
        """Асинхронная проверка юзернеймов"""
        try:
            # Инициализация клиентов
            clients = await self.initialize_clients(parallel_workers)
            if not clients:
                logging.error("❌ Нет рабочих клиентов для проверки")
                return

            # Создание очереди задач
            task_queue = asyncio.Queue()
            for username in self.usernames:
                await task_queue.put(username)

            logging.info(f"🔧 Запуск {len(clients)} воркеров для {task_queue.qsize()} задач")

            # Запуск воркеров
            workers = []
            for worker_id, client in enumerate(clients, 1):
                worker = asyncio.create_task(
                    self.worker_function(worker_id, client, task_queue)
                )
                workers.append(worker)

            # Ожидание завершения
            await asyncio.gather(*workers)

            logging.info("✅ Проверка завершена")

        except Exception as e:
            logging.error(f"❌ Ошибка в check_usernames_async: {e}")
            logging.error(traceback.format_exc())

    async def initialize_clients(self, max_clients: int) -> List[Tuple[int, TelegramClient]]:
        """Инициализация Telegram клиентов"""
        clients = []

        for i, (session_path, json_path) in enumerate(self.sessions):
            if len(clients) >= max_clients:
                break

            try:
                # Загрузка учетных данных
                with open(json_path, "r", encoding="utf-8") as f:
                    creds = json.load(f)

                api_id = creds.get("api_id") or creds.get("app_id")
                api_hash = creds.get("api_hash") or creds.get("app_hash")

                if not api_id or not api_hash:
                    logging.warning(f"⚠️ Отсутствуют учетные данные в {json_path}")
                    continue

                # Создание временной копии сессии
                temp_session = f"temp_{os.path.basename(session_path)}"
                if os.path.exists(session_path):
                    shutil.copy2(session_path, temp_session)

                # Инициализация клиента
                client = TelegramClient(temp_session, api_id, api_hash)
                await client.connect()

                if not await client.is_user_authorized():
                    logging.warning(f"⚠️ Сессия не авторизована: {session_path}")
                    await client.disconnect()
                    continue

                clients.append((len(clients) + 1, client))
                logging.info(f"✅ Клиент {len(clients)} инициализирован")

            except Exception as e:
                logging.error(f"❌ Ошибка инициализации клиента {session_path}: {e}")
                continue

        self.active_workers = len(clients)
        return clients

    async def worker_function(self, worker_id: int, client: TelegramClient, task_queue: asyncio.Queue):
        """Функция воркера для обработки задач"""
        logging.info(f"🔧 Worker-{worker_id} запущен")

        try:
            while not self.stop_flag and not task_queue.empty():
                if self.pause_flag:
                    await asyncio.sleep(1)
                    continue

                try:
                    username = await asyncio.wait_for(task_queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

                # Обработка юзернейма
                result = await self.process_username(worker_id, client, username)

                # Отправка результата в GUI
                self.result_queue.put(result)

                # Обновление статистики
                self.stats['checked'] += 1
                if result.status == "Успех":
                    self.stats['success'] += 1
                    if result.common_chats_count > 0:
                        self.stats['common_chats_found'] += 1
                        self.stats['total_common_chats'] += result.common_chats_count
                else:
                    self.stats['errors'] += 1

                # Случайная задержка для избежания лимитов
                delay = random.uniform(2, 5)
                await asyncio.sleep(delay)

        except Exception as e:
            logging.error(f"❌ Worker-{worker_id} критическая ошибка: {e}")
        finally:
            await client.disconnect()
            self.active_workers -= 1
            logging.info(f"🔧 Worker-{worker_id} завершен")

    async def process_username(self, worker_id: int, client: TelegramClient, username: str) -> CheckResult:
        """Обработка одного юзернейма"""
        try:
            logging.info(f"🔍 Worker-{worker_id} проверяет {username}")

            # Получение информации о пользователе
            try:
                entity = await asyncio.wait_for(
                    client.get_entity(username),
                    timeout=30
                )
            except Exception as e:
                error_msg = self.translate_error(str(e))
                return CheckResult(
                    username=username,
                    has_common_chats="Нет",
                    common_chats_count=0,
                    status="Ошибка",
                    details=error_msg,
                    timestamp=datetime.datetime.now()
                )

            # Проверка типа entity
            if hasattr(entity, 'bot') and entity.bot:
                return CheckResult(
                    username=username,
                    has_common_chats="Нет",
                    common_chats_count=0,
                    status="Бот",
                    details="Аккаунт является ботом",
                    timestamp=datetime.datetime.now()
                )
            elif hasattr(entity, 'broadcast') and entity.broadcast:
                return CheckResult(
                    username=username,
                    has_common_chats="Нет",
                    common_chats_count=0,
                    status="Канал",
                    details="Аккаунт является каналом",
                    timestamp=datetime.datetime.now()
                )

            # Получение общих чатов
            common_chats = await self.get_common_chats(client, entity)

            return CheckResult(
                username=username,
                has_common_chats="Да" if common_chats else "Нет",
                common_chats_count=len(common_chats),
                status="Успех",
                details=f"Найдено {len(common_chats)} общих чатов",
                timestamp=datetime.datetime.now()
            )

        except FloodWaitError as e:
            logging.warning(f"⚠️ Worker-{worker_id} FloodWait {e.seconds} сек.")
            await asyncio.sleep(e.seconds + 2)
            # Возвращаем задачу в очередь
            asyncio.create_task(self.retry_username(username))
            return CheckResult(
                username=username,
                has_common_chats="Нет",
                common_chats_count=0,
                status="FloodWait",
                details=f"Ожидание {e.seconds} секунд",
                timestamp=datetime.datetime.now()
            )
        except Exception as e:
            error_msg = self.translate_error(str(e))
            logging.error(f"❌ Worker-{worker_id} ошибка на {username}: {error_msg}")
            return CheckResult(
                username=username,
                has_common_chats="Нет",
                common_chats_count=0,
                status="Ошибка",
                details=error_msg,
                timestamp=datetime.datetime.now()
            )

    async def get_common_chats(self, client: TelegramClient, entity) -> List:
        """Получение списка общих чатов"""
        try:
            common_chats = await client(functions.messages.GetCommonChatsRequest(
                user_id=entity,
                max_id=0,
                limit=100
            ))
            return getattr(common_chats, 'chats', [])
        except Exception as e:
            logging.warning(f"⚠️ Ошибка получения общих чатов: {e}")
            return []

    def translate_error(self, error_msg: str) -> str:
        """Перевод ошибок Telegram на русский"""
        error_translations = {
            "No user has": "Пользователь не существует",
            "Could not find": "Пользователь не найден",
            "Cannot find": "Пользователь не найден",
            "A wait of": "Требуется ожидание",
            "database is locked": "База данных заблокирована",
            "Timeout": "Таймаут соединения",
            "ConnectionError": "Ошибка соединения",
        }

        for eng, rus in error_translations.items():
            if eng in error_msg:
                return rus
        return error_msg

    async def retry_username(self, username: str):
        """Повторная обработка юзернейма после ошибки"""
        await asyncio.sleep(10)  # Задержка перед повторной попыткой
        # Здесь можно добавить логику повторной обработки

    def toggle_pause(self):
        """Пауза/продолжение проверки"""
        self.pause_flag = not self.pause_flag
        status = "⏸️ Приостановлено" if self.pause_flag else "▶️ Продолжено"
        logging.info(status)
        self.update_button_states()

    def stop_checking(self):
        """Остановка проверки"""
        self.stop_flag = True
        logging.info("🛑 Проверка остановлена")
        self.update_button_states()

    def retry_errors(self):
        """Повторная проверка юзернеймов с ошибками"""
        error_usernames = [r.username for r in self.results if r.status != "Успех"]
        if not error_usernames:
            messagebox.showinfo("Информация", "Нет юзернеймов с ошибками для повторной проверки")
            return

        self.usernames = error_usernames
        logging.info(f"🔄 Повторная проверка {len(error_usernames)} юзернеймов с ошибками")
        self.start_checking()

    def update_button_states(self):
        """Обновление состояний кнопок"""
        # Здесь можно добавить логику изменения состояний кнопок
        pass

    def auto_save(self):
        """Автосохранение результатов"""
        try:
            if self.results:
                df = self.prepare_dataframe()
                df.to_excel("autosave_results.xlsx", index=False)
                logging.info("💾 Автосохранение выполнено")
        except Exception as e:
            logging.error(f"❌ Ошибка автосохранения: {e}")

    def prepare_dataframe(self) -> pd.DataFrame:
        """Подготовка DataFrame для сохранения"""
        data = []
        for result in self.results:
            data.append({
                "Username": result.username,
                "Общие_группы": result.has_common_chats,
                "Количество_чатов": result.common_chats_count,
                "Статус": result.status,
                "Детали": result.details,
                "Время_проверки": result.timestamp
            })
        return pd.DataFrame(data)

    def save_to_excel(self):
        """Сохранение результатов в Excel"""
        if not self.results:
            messagebox.showwarning("Предупреждение", "Нет данных для сохранения")
            return

        try:
            path = filedialog.asksaveasfilename(
                defaultextension=".xlsx",
                filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")]
            )
            if path:
                df = self.prepare_dataframe()
                df.to_excel(path, index=False)
                logging.info(f"💾 Результаты сохранены в {path}")
                messagebox.showinfo("Успех", f"Файл сохранен: {path}")
        except Exception as e:
            logging.error(f"❌ Ошибка сохранения: {e}")
            messagebox.showerror("Ошибка", f"Не удалось сохранить файл: {e}")

    def clear_log(self):
        """Очистка лога"""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state=tk.DISABLED)
        logging.info("🧹 Лог очищен")

    def copy_log_to_clipboard(self):
        """Копирование лога в буфер обмена"""
        try:
            log_content = self.log_text.get(1.0, tk.END)
            self.root.clipboard_clear()
            self.root.clipboard_append(log_content)
            logging.info("📋 Лог скопирован в буфер обмена")
            messagebox.showinfo("Успех", "Лог скопирован в буфер обмена")
        except Exception as e:
            logging.error(f"❌ Ошибка копирования лога: {e}")


class QueueHandler(logging.Handler):
    """Кастомный обработчик логов для работы с очередью"""

    def __init__(self, log_queue):
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record):
        self.log_queue.put(record)


# real_test.py - Ҳақиқий сессия билан тестириш
def real_telegram_test():
    """
    Ҳақиқий Telegram API билан тестириш учун:
    1. Битта сессия файли тайёрланг
    2. 5-10 та юзернейм билан тест бажаринг
    3. Натижаларни текширинг
    """

    # Тест учун юзернеймлар
    test_users = [
        "durov",  # Ҳақиқий юзер
        "telegram",  # Канал
        "not_exist_123"  # Мавжуд булмаган
    ]

    with open("real_test.txt", "w") as f:
        f.write("\n".join(test_users))

    print("🔧 Ҳақиқий Telegram тести...")
    # Дарров скриптни ишга туширинг ва натижаларни кутинг

if __name__ == "__main__":
    try:
        root = tk.Tk()
        app = TelegramCheckerApp(root)
        root.mainloop()
    except Exception as e:
        logging.critical(f"🔥 Критическая ошибка приложения: {e}")
        messagebox.showerror("Критическая ошибка", f"Приложение завершено с ошибкой: {e}")