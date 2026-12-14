# -*- coding: utf-8 -*-
"""
Стикеры пациентов — учёт фамилий, дат сдачи и комментариев.

Версия 2.0: добавлены виджеты рабочего стола (перетаскиваемые стикеры без рамки).

Запуск:        python patient_stickers.py
Сборка в .exe: см. build_exe.bat
Данные:        %APPDATA%\\PatientStickers\\patients.db
"""

import ctypes
import datetime as dt
import os
import sqlite3
import sys
import tkinter as tk
from tkinter import messagebox, ttk

APP_TITLE = "Стикеры пациентов"

# --- Палитра ---------------------------------------------------------------
BG = "#F6F2E9"
CARD_COLORS = ["#FFF4B8", "#FFE0B2", "#D7F0C4", "#C9E4FF", "#FFD6E7", "#E6DCFA"]
CARD_DONE_BG = "#E9E9E6"
DONE_FG = "#8A8A85"
INK = "#2B2B28"
BORDER = "#DDD6C6"


# --- Шрифты -----------------------------------------------------------------
def _font(size, style=""):
    family = "Segoe UI"
    return (family, size, style) if style else (family, size)


F_SURNAME = _font(14, "bold")
F_SURNAME_DONE = _font(14, "bold overstrike")
F_DATE = _font(10)
F_DATE_DONE = _font(10, "overstrike")
F_COMMENT = _font(10)
F_COMMENT_DONE = _font(10, "overstrike")
F_SMALL = _font(9)
F_TITLE = _font(16, "bold")
F_W_SURNAME = _font(12, "bold")
F_W_SURNAME_DONE = _font(12, "bold overstrike")


# --- Дата -------------------------------------------------------------------
def parse_date(text, base=None):
    """'23.11.2026', '23.11', '23', 'сегодня', '+3' -> ISO или None."""
    text = (text or "").strip().lower()
    if not text:
        return None
    today = base or dt.date.today()
    if text in ("сегодня", "today", "с"):
        return today.isoformat()
    if text == "завтра":
        return (today + dt.timedelta(days=1)).isoformat()
    if text.startswith("+") and text[1:].isdigit():
        return (today + dt.timedelta(days=int(text[1:]))).isoformat()
    text = text.replace("-", ".").replace("/", ".").replace(",", ".")
    parts = [p for p in text.split(".") if p != ""]
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return None
    if len(nums) == 1:
        day, month, year = nums[0], today.month, today.year
    elif len(nums) == 2:
        day, month, year = nums[0], nums[1], today.year
    elif len(nums) == 3:
        day, month, year = nums
        if year < 100:
            year += 2000
    else:
        return None
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError:
        return None


def human_date(iso):
    if not iso:
        return "без даты"
    try:
        d = dt.date.fromisoformat(iso)
    except ValueError:
        return "без даты"
    delta = (d - dt.date.today()).days
    if delta == 0:
        tail = "сегодня"
    elif delta == 1:
        tail = "завтра"
    elif delta == -1:
        tail = "вчера"
    elif delta > 1:
        tail = f"через {delta} дн."
    else:
        tail = f"{abs(delta)} дн. назад"
    return f"{d.strftime('%d.%m.%Y')} · {tail}"


# --- Хранилище --------------------------------------------------------------
def db_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(base, "PatientStickers")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "patients.db")


class Storage:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS patients(
                   id       INTEGER PRIMARY KEY AUTOINCREMENT,
                   surname  TEXT NOT NULL,
                   due      TEXT,
                   comment  TEXT DEFAULT '',
                   done     INTEGER DEFAULT 0,
                   created  TEXT NOT NULL
               )"""
        )
        # миграция под виджеты рабочего стола
        have = {r[1] for r in self.conn.execute("PRAGMA table_info(patients)")}
        for col, decl in (("w_on", "INTEGER DEFAULT 0"),
                          ("wx", "INTEGER"),
                          ("wy", "INTEGER"),
                          ("w_top", "INTEGER DEFAULT 1")):
            if col not in have:
                self.conn.execute(f"ALTER TABLE patients ADD COLUMN {col} {decl}")
        self.conn.commit()

    def add(self, surname, due, comment):
        cur = self.conn.execute(
            "INSERT INTO patients(surname, due, comment, done, created) VALUES (?,?,?,0,?)",
            (surname, due, comment or "", dt.datetime.now().isoformat(timespec="seconds")),
        )
        self.conn.commit()
        return cur.lastrowid

    def update(self, pid, surname, due, comment):
        self.conn.execute("UPDATE patients SET surname=?, due=?, comment=? WHERE id=?",
                          (surname, due, comment or "", pid))
        self.conn.commit()

    def delete(self, pid):
        self.conn.execute("DELETE FROM patients WHERE id=?", (pid,))
        self.conn.commit()

    def toggle(self, pid, done):
        self.conn.execute("UPDATE patients SET done=? WHERE id=?", (1 if done else 0, pid))
        self.conn.commit()

    # -- виджеты --
    def set_widget(self, pid, on, top=None):
        if top is None:
            self.conn.execute("UPDATE patients SET w_on=? WHERE id=?", (1 if on else 0, pid))
        else:
            self.conn.execute("UPDATE patients SET w_on=?, w_top=? WHERE id=?",
                              (1 if on else 0, 1 if top else 0, pid))
        self.conn.commit()

    def set_top(self, pid, top):
        self.conn.execute("UPDATE patients SET w_top=? WHERE id=?", (1 if top else 0, pid))
        self.conn.commit()

    def save_pos(self, pid, x, y):
        self.conn.execute("UPDATE patients SET wx=?, wy=? WHERE id=?", (int(x), int(y), pid))
        self.conn.commit()

    def get(self, pid):
        r = self.conn.execute(
            "SELECT id, surname, due, comment, done, w_on, wx, wy, w_top "
            "FROM patients WHERE id=?", (pid,)).fetchone()
        return self._row(r) if r else None

    @staticmethod
    def _row(r):
        return dict(id=r[0], surname=r[1], due=r[2], comment=r[3], done=bool(r[4]),
                    w_on=bool(r[5]), wx=r[6], wy=r[7], w_top=bool(r[8]))

    def query(self, needle="", mode="all"):
        sql = ("SELECT id, surname, due, comment, done, w_on, wx, wy, w_top "
               "FROM patients")
        where = []
        if mode == "active":
            where.append("done=0")
        elif mode == "done":
            where.append("done=1")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY done ASC, (due IS NULL), due ASC, id DESC"
        items = [self._row(r) for r in self.conn.execute(sql).fetchall()]
        # поиск по-русски средствами Python: SQLite lower() не знает кириллицу
        needle = needle.strip().lower()
        if needle:
            items = [i for i in items
                     if needle in i["surname"].lower() or needle in (i["comment"] or "").lower()]
        return items

    def counts(self):
        active, done = self.conn.execute(
            "SELECT SUM(done=0), SUM(done=1) FROM patients").fetchone()
        return (active or 0, done or 0)


# --- Диалог добавления / редактирования -------------------------------------
class EditDialog(tk.Toplevel):
    def __init__(self, master, title, on_save, surname="", due=None, comment=""):
        super().__init__(master)
        self.title(title)
        self.configure(bg="white", padx=20, pady=16)
        self.resizable(False, False)
        self.transient(master)
        self.on_save = on_save

        tk.Label(self, text="Фамилия пациента", bg="white", font=F_SMALL,
                 fg="#555").grid(row=0, column=0, sticky="w")
        self.surname_var = tk.StringVar(value=surname)
        ent = ttk.Entry(self, textvariable=self.surname_var, font=_font(12), width=32)
        ent.grid(row=1, column=0, sticky="we", pady=(2, 10))

        tk.Label(self, text="Дата сдачи  (23.11.2026 · 23.11 · сегодня · +3)", bg="white",
                 font=F_SMALL, fg="#555").grid(row=2, column=0, sticky="w")
        self.date_var = tk.StringVar(
            value=(dt.date.fromisoformat(due).strftime("%d.%m.%Y") if due else ""))
        ttk.Entry(self, textvariable=self.date_var, font=_font(12),
                  width=32).grid(row=3, column=0, sticky="we", pady=(2, 10))

        tk.Label(self, text="Комментарий", bg="white", font=F_SMALL,
                 fg="#555").grid(row=4, column=0, sticky="w")
        self.txt = tk.Text(self, height=4, width=32, font=_font(11), wrap="word",
                           relief="solid", borderwidth=1, highlightthickness=0)
        self.txt.insert("1.0", comment or "")
        self.txt.grid(row=5, column=0, sticky="we", pady=(2, 14))

        btns = tk.Frame(self, bg="white")
        btns.grid(row=6, column=0, sticky="e")
        ttk.Button(btns, text="Сохранить", command=self._save).pack(side="left")
        ttk.Button(btns, text="Отмена", command=self.destroy).pack(side="left", padx=(8, 0))

        self.bind("<Return>", lambda e: self._save())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        ent.focus_set()

    def _save(self):
        surname = self.surname_var.get().strip()
        if not surname:
            messagebox.showwarning("Не хватает данных", "Введите фамилию пациента.",
                                   parent=self)
            return
        raw = self.date_var.get().strip()
        due = parse_date(raw)
        if raw and not due:
            messagebox.showwarning("Дата не распознана",
                                   "Введите дату как 23.11.2026, 23.11 или «сегодня».",
                                   parent=self)
            return
        self.on_save(surname, due, self.txt.get("1.0", "end").strip())
        self.destroy()


# --- Виджет рабочего стола --------------------------------------------------
class DesktopWidget(tk.Toplevel):
    """Стикер без рамки, который висит прямо на рабочем столе и таскается мышью."""

    WIDTH = 250

    def __init__(self, app, item):
        super().__init__(app)
        self.app = app
        self.pid = item["id"]
        self._drag = None
        self._last_pos = None
        self.overrideredirect(True)
        try:
            self.attributes("-toolwindow", True)   # не показывать на панели задач
        except tk.TclError:
            pass
        self.attributes("-alpha", 0.97)
        self.configure(bg=BORDER)

        self._build()
        self.apply(item)
        self._apply_top(item.get("w_top", True))
        self._place(item)

    # -- построение (один раз) ----------------------------------------------
    def _build(self):
        self.shell = tk.Frame(self, bg=CARD_COLORS[0], padx=1, pady=1)
        self.shell.pack(fill="both", expand=True, padx=1, pady=1)

        self.head = tk.Frame(self.shell, bg=CARD_COLORS[0], cursor="fleur")
        self.head.pack(fill="x", padx=10, pady=(9, 2))

        self.name = tk.Label(self.head, text="", anchor="w", justify="left",
                             wraplength=self.WIDTH - 60)
        self.name.pack(side="left", fill="x", expand=True)

        self.close = tk.Label(self.head, text="✕", fg="#A9A29A", font=F_SMALL,
                              cursor="hand2", padx=3)
        self.close.pack(side="right")
        self.close.bind("<Button-1>", lambda e: self.app.close_widget(self.pid, remember=False))

        self.accent = tk.Frame(self.shell, height=1)
        self.accent.pack(fill="x", padx=10, pady=(4, 0))

        self.date = tk.Label(self.shell, text="", anchor="w", justify="left",
                             wraplength=self.WIDTH - 24)
        self.date.pack(fill="x", padx=10, pady=(6, 0))

        self.comment = tk.Label(self.shell, text="", anchor="w", justify="left",
                                wraplength=self.WIDTH - 24)

        self.foot = tk.Frame(self.shell)
        self.foot.pack(fill="x", padx=6, pady=(7, 5))
        self.btn_done = self._chip(self.foot, "Готово", lambda: self._toggle_done())
        self.btn_done.pack(side="left")
        self.btn_top = self._chip(self.foot, "Поверх", lambda: self.app.toggle_top(self.pid))
        self.btn_top.pack(side="left", padx=(2, 0))
        self._chip(self.foot, "Список", self.app.show_manager).pack(side="right")
        self._chip(self.foot, "Правка", lambda: self.app.edit_by_id(self.pid)).pack(
            side="right", padx=(0, 2))

        for w in (self, self.shell, self.head, self.name, self.date, self.comment):
            w.bind("<Button-1>", self._start_drag)
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", self._end_drag)
            w.bind("<Double-Button-1>", lambda e: self._toggle_done())
            w.bind("<Button-3>", lambda e: self.app.show_manager())

    def _chip(self, parent, text, cmd):
        b = tk.Label(parent, text=text, fg="#55544E", font=F_SMALL, cursor="hand2",
                     padx=6, pady=2)
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg="#EFEADE"))
        b.bind("<Leave>", lambda e: b.configure(bg=b._base_bg))
        return b

    def _toggle_done(self):
        item = self.app.storage.get(self.pid)
        if item:
            self.app.toggle(self.pid, not item["done"])

    # -- обновление содержимого без пересборки ------------------------------
    def apply(self, item):
        done = item["done"]
        bg = CARD_DONE_BG if done else CARD_COLORS[item["id"] % len(CARD_COLORS)]
        self._bg = bg
        for w in (self.shell, self.head, self.date, self.comment, self.foot):
            w.configure(bg=bg)
        for child in self.foot.winfo_children():
            child._base_bg = bg
            child.configure(bg=bg)
        self.accent.configure(bg="#B9B3A3" if done else "#D8CFB4")

        self.name.configure(text=item["surname"], bg=bg,
                            fg=DONE_FG if done else INK,
                            font=F_W_SURNAME_DONE if done else F_W_SURNAME)
        self.date.configure(text=human_date(item["due"]), bg=bg,
                            fg=DONE_FG if done else "#5A5A54",
                            font=F_DATE_DONE if done else F_DATE)
        if item["comment"]:
            self.comment.configure(text=item["comment"], bg=bg,
                                   fg=DONE_FG if done else "#3C3C38",
                                   font=F_COMMENT_DONE if done else F_COMMENT)
            self.comment.pack(fill="x", padx=10, pady=(4, 0))
        else:
            self.comment.pack_forget()

        self.btn_done.configure(text="Вернуть" if done else "Готово")
        self.btn_top.configure(text="Обычно" if item.get("w_top", True) else "Поверх")
        self._fit()

    def _fit(self):
        """Подогнать размер под содержимое, не сдвигая окно."""
        pos = self._last_pos or (self.winfo_x(), self.winfo_y())
        self.update_idletasks()
        w = max(self.winfo_reqwidth(), self.WIDTH)
        h = self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{pos[0]}+{pos[1]}")
        self._last_pos = pos

    def refresh(self, item):
        self.apply(item)

    def _apply_top(self, top):
        try:
            self.attributes("-topmost", bool(top))
        except tk.TclError:
            pass

    def _place(self, item):
        self.update_idletasks()
        w = max(self.winfo_reqwidth(), self.WIDTH)
        h = self.winfo_reqheight()
        x, y = item.get("wx"), item.get("wy")
        if x is None or y is None:
            idx = len(self.app.widgets)
            x, y = 80 + idx * 28, 90 + idx * 28
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = min(max(int(x), 0), max(sw - w - 4, 0))
        y = min(max(int(y), 0), max(sh - h - 60, 0))
        self.geometry(f"{w}x{h}+{x}+{y}")
        self._last_pos = (x, y)

    # -- перетаскивание -----------------------------------------------------
    def _start_drag(self, event):
        self._drag = (event.x_root - self.winfo_x(), event.y_root - self.winfo_y())
        self.lift()
        return "break"

    def _on_drag(self, event):
        if not self._drag:
            return "break"
        dx, dy = self._drag
        nx, ny = event.x_root - dx, event.y_root - dy
        # полная геометрия: при overrideredirect Tk иначе откатывает позицию
        self.geometry(f"{self.winfo_width()}x{self.winfo_height()}+{nx}+{ny}")
        # winfo_x/y обновляются с задержкой, поэтому запоминаем сами
        self._last_pos = (nx, ny)
        self.after(1, lambda: self._apply_pos(nx, ny))
        return "break"

    def _apply_pos(self, x, y):
        """Повторно подтвердить позицию: Tk иногда откладывает её применение."""
        try:
            self.geometry(f"{self.winfo_width()}x{self.winfo_height()}+{x}+{y}")
            self._last_pos = (x, y)
        except tk.TclError:
            pass

    def _end_drag(self, event):
        if not self._drag:
            return
        self._drag = None
        x, y = self._last_pos or (self.winfo_x(), self.winfo_y())
        self.app.storage.save_pos(self.pid, x, y)


# --- Карточка-стикер (в списке) ---------------------------------------------
class Card(tk.Frame):
    def __init__(self, master, item, app):
        done = item["done"]
        bg = CARD_DONE_BG if done else CARD_COLORS[item["id"] % len(CARD_COLORS)]
        super().__init__(master, bg=bg, padx=14, pady=12, highlightthickness=1,
                         highlightbackground="#E0DACC" if not done else "#D8D8D4")
        self.item = item
        self.app = app

        head = tk.Frame(self, bg=bg)
        head.pack(fill="x")
        tk.Label(head, text=item["surname"], bg=bg, fg=DONE_FG if done else INK,
                 font=F_SURNAME_DONE if done else F_SURNAME, anchor="w",
                 justify="left", wraplength=180).pack(side="left", fill="x", expand=True)

        check = tk.Label(head, text="☑" if done else "☐", bg=bg,
                         fg="#4E9A51" if done else "#A9A9A2", font=_font(16),
                         cursor="hand2")
        check.pack(side="right")
        check.bind("<Button-1>", lambda e: app.toggle(item["id"], not done))

        tk.Label(self, text="Сдача: " + human_date(item["due"]), bg=bg,
                 fg=DONE_FG if done else "#5A5A54",
                 font=F_DATE_DONE if done else F_DATE, anchor="w").pack(fill="x", pady=(6, 0))

        if item["comment"]:
            tk.Label(self, text=item["comment"], bg=bg, fg=DONE_FG if done else "#3C3C38",
                     font=F_COMMENT_DONE if done else F_COMMENT, anchor="w",
                     justify="left", wraplength=210).pack(fill="x", pady=(6, 0))

        actions = tk.Frame(self, bg=bg)
        actions.pack(fill="x", pady=(10, 0))
        self._mini(actions, "↩ Вернуть" if done else "✓ Готово",
                   lambda: app.toggle(item["id"], not done), bg)
        self._mini(actions,
                   "Снять" if item.get("w_on") else "На стол",
                   lambda: app.toggle_widget(item["id"]), bg,
                   fg="#7A6A2F").pack(side="right")
        self._mini(actions, "✎", lambda: app.edit(item), bg).pack(side="right")
        self._mini(actions, "✕", lambda: app.delete(item), bg,
                   fg="#B4544B").pack(side="right")

        for w in (self, head):
            w.bind("<Double-Button-1>", lambda e: app.toggle(item["id"], not done))

    def _mini(self, parent, text, cmd, bg, fg=INK):
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=F_SMALL, cursor="hand2",
                     padx=6, pady=2)
        b.pack(side="left")
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg="#EFEADE"))
        b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b


# --- Прокручиваемая область -------------------------------------------------
class ScrollArea(tk.Frame):
    def __init__(self, master):
        super().__init__(master, bg=BG)
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=BG)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._sync)
        self.canvas.bind("<Configure>", self._sync)
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-2, "units"), add="+")
        self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(2, "units"), add="+")

    def _sync(self, event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.itemconfigure(self._win, width=self.canvas.winfo_width())

    def _wheel(self, event):
        widget = self.winfo_containing(event.x_root, event.y_root)
        p = widget
        while p is not None:
            if p is self.canvas or p is self.body:
                self.canvas.yview_scroll(int(-event.delta / 120), "units")
                return
            p = getattr(p, "master", None)

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()


# --- Приложение -------------------------------------------------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1000x720")
        self.minsize(680, 480)
        self.configure(bg=BG)
        self.storage = Storage(db_path())
        self.cards = []
        self.widgets = {}
        self.filter_mode = "active" if self.storage.counts()[0] else "all"
        self._last_cols = 0
        self._told_about_hide = False

        self._build_toolbar()
        self.area = ScrollArea(self)
        self.area.pack(fill="both", expand=True, padx=18, pady=(0, 4))
        self.area.canvas.bind("<Configure>", self._on_resize, add="+")
        self._build_footer()

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind("<Control-n>", lambda e: self.add())
        self.bind("<Control-f>", lambda e: self.search_ent.focus_set())
        self.after(60, self.refresh)
        self.after(300, self.restore_widgets)

    # -- разметка -----------------------------------------------------------
    def _build_toolbar(self):
        bar = tk.Frame(self, bg="white", padx=18, pady=12)
        bar.pack(fill="x")

        tk.Label(bar, text="Стикеры пациентов", bg="white", fg=INK,
                 font=F_TITLE).pack(side="left")

        ttk.Button(bar, text="＋ Добавить", command=self.add).pack(side="right")
        ttk.Button(bar, text="Виджеты на стол", command=self.widgets_all).pack(
            side="right", padx=(0, 8))

        self.search_var = tk.StringVar()
        self.search_ent = ttk.Entry(bar, textvariable=self.search_var, width=24,
                                    font=_font(11))
        self.search_ent.pack(side="right", padx=(0, 10))
        self.search_var.trace_add("write", lambda *a: self.refresh())

        self.filter_btns = {}
        filters = tk.Frame(bar, bg="white")
        filters.pack(side="right", padx=(0, 12))
        for key, label in (("all", "Все"), ("active", "Активные"), ("done", "Готовые")):
            b = tk.Label(filters, text=label, bg="white", fg="#6B6B64", font=F_SMALL,
                         padx=8, pady=4, cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda e, k=key: self.set_filter(k))
            self.filter_btns[key] = b

    def _build_footer(self):
        foot = tk.Frame(self, bg=BG, padx=20, pady=8)
        foot.pack(fill="x")
        self.stats = tk.Label(foot, text="", bg=BG, fg="#7A7A72", font=F_SMALL)
        self.stats.pack(side="left")
        tk.Label(foot, text="Ctrl+N — новый стикер · двойной клик — вычеркнуть · "
                            "правый клик по виджету — список",
                 bg=BG, fg="#9A9A92", font=F_SMALL).pack(side="right")

    def set_filter(self, key):
        self.filter_mode = key
        self.refresh()

    # -- список -------------------------------------------------------------
    def refresh(self):
        for key, btn in self.filter_btns.items():
            active = key == self.filter_mode
            btn.configure(bg="#2B2B28" if active else "white",
                          fg="white" if active else "#6B6B64")
        self.area.clear()
        self.cards = []
        rows = self.storage.query(self.search_var.get(), self.filter_mode)

        if not rows:
            msg = ("Пока пусто — нажмите «＋ Добавить»." if not self.search_var.get().strip()
                   else "Ничего не найдено.")
            tk.Label(self.area.body, text=msg, bg=BG, fg="#9A9A92",
                     font=_font(12)).pack(pady=60)
        else:
            for item in rows:
                self.cards.append(Card(self.area.body, item, self))
            self._place_cards()

        active, done = self.storage.counts()
        extra = f"   ·   на столе: {len(self.widgets)}" if self.widgets else ""
        self.stats.configure(text=f"Активных: {active}   ·   Вычеркнуто: {done}{extra}")
        self.sync_widgets()

    def _on_resize(self, event=None):
        cols = max(1, self.area.canvas.winfo_width() // 300)
        if cols != self._last_cols:
            self._last_cols = cols
            self.after_idle(self._place_cards)

    def _place_cards(self):
        if not self.cards:
            return
        cols = max(1, max(self.area.canvas.winfo_width(), 320) // 300)
        self._last_cols = cols
        for c in range(self.area.body.grid_size()[0]):
            self.area.body.columnconfigure(c, weight=0, uniform="")
        for c in range(cols):
            self.area.body.columnconfigure(c, weight=1, uniform="cards")
        for i, card in enumerate(self.cards):
            card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=7, pady=7)

    # -- виджеты ------------------------------------------------------------
    def spawn_widget(self, item, announce=True):
        if item["id"] in self.widgets:
            w = self.widgets[item["id"]]
            w.lift()
            return w
        self.storage.set_widget(item["id"], True)
        w = DesktopWidget(self, item)
        self.widgets[item["id"]] = w
        self.refresh()
        return w

    def close_widget(self, pid, remember=True):
        if remember:
            self.storage.set_widget(pid, False)
        w = self.widgets.pop(pid, None)
        if w is not None:
            try:
                w.destroy()
            except tk.TclError:
                pass
        self.refresh()
        if remember and not self.widgets and self.state() == "withdrawn":
            self.show_manager()

    def toggle_widget(self, pid):
        if pid in self.widgets:
            self.close_widget(pid)
        else:
            item = self.storage.get(pid)
            if item:
                self.spawn_widget(item)

    def toggle_top(self, pid):
        item = self.storage.get(pid)
        if not item:
            return
        new_top = not item["w_top"]
        self.storage.set_top(pid, new_top)
        w = self.widgets.get(pid)
        if w:
            w._apply_top(new_top)
            w.refresh(self.storage.get(pid))

    def widgets_all(self):
        """Показать/убрать виджеты для всех активных стикеров."""
        active = self.storage.query("", "active")
        if self.widgets:
            for pid in list(self.widgets):
                self.close_widget(pid)
            return
        if not active:
            messagebox.showinfo("Нет стикеров",
                                "Сначала добавьте хотя бы один активный стикер.", parent=self)
            return
        for item in active[:12]:
            self.spawn_widget(item, announce=False)

    def restore_widgets(self):
        for item in self.storage.query("", "all"):
            if item["w_on"] and item["id"] not in self.widgets:
                self.spawn_widget(item, announce=False)

    def sync_widgets(self):
        for pid, w in list(self.widgets.items()):
            item = self.storage.get(pid)
            if item is None:
                w.destroy()
                self.widgets.pop(pid, None)
            else:
                w.refresh(item)

    def show_manager(self):
        self.deiconify()
        self.lift()
        self.focus_force()
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))

    def on_close(self):
        if self.widgets and not self._told_about_hide:
            self._told_about_hide = True
            messagebox.showinfo(
                "Стикеры останутся на столе",
                "Список свернётся, а виджеты останутся на рабочем столе.\n\n"
                "Вернуться к списку — кнопка «Список» на любом стикере "
                "или правый клик по нему.", parent=self)
        if self.widgets:
            self.withdraw()
        else:
            self.destroy()

    # -- действия -----------------------------------------------------------
    def add(self):
        EditDialog(self, "Новый стикер", self._create)

    def _create(self, surname, due, comment):
        self.storage.add(surname, due, comment)
        self.refresh()

    def edit(self, item):
        def save(surname, due, comment):
            self.storage.update(item["id"], surname, due, comment)
            self.refresh()
        EditDialog(self, "Изменить стикер", save, item["surname"], item["due"],
                   item["comment"])

    def edit_by_id(self, pid):
        item = self.storage.get(pid)
        if item:
            self.edit(item)

    def toggle(self, pid, done):
        self.storage.toggle(pid, done)
        self.refresh()

    def delete(self, item):
        if messagebox.askyesno("Удалить стикер",
                               f"Удалить стикер «{item['surname']}»?", parent=self):
            self.storage.delete(item["id"])
            if item["id"] in self.widgets:
                self.close_widget(item["id"], remember=False)
            self.refresh()


def main():
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
