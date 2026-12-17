import json
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
from pypdf import PdfReader
import pyttsx3


class AccessibleBookReader:

    def __init__(self, root):
        self.root = root
        self.root.title("قارئ الكتب والمستندات الميسّر - Accessible Reader")
        self.root.geometry("950x620")
        self.root.configure(bg="#121212")  # خلفية داكنة عالية التباين

        # متغيرات الحالة
        self.pages_text = []
        self.current_page = 0
        self.current_file = ""
        self.is_reading = False
        self.auto_advance = True  # ميزة الانتقال التلقائي مفعلة افتراضياً
        self.speech_rate = 160
        self.progress_file = "reading_progress.json"
        self.active_engine = None
        self.read_session_id = 0  # لمنع تداخل الخيوط عند الإيقاف أو تغيير الصفحة

        # إعداد الواجهة واختصارات لوحة المفاتيح
        self._build_ui()
        self._bind_shortcuts()

        # ترحيب صوتي عند التشغيل
        self.speak_feedback(
            "مرحباً بك في قارئ الكتب الميسّر. الانتقال التلقائي مفعل. اضغط"
            " كنترول O لفتح ملف، أو مسافة للبدء والإيقاف."
        )

    def _build_ui(self):
        # شريط المعلومات العلوي
        self.status_label = tk.Label(
            self.root,
            text="لم يتم تحميل أي ملف (اضغط Ctrl + O لفتح ملف PDF أو TXT)",
            font=("Arial", 15, "bold"),
            bg="#1E1E1E",
            fg="#FFD700",
            pady=15,
        )
        self.status_label.pack(fill=tk.X)

        # منطقة عرض النص بخط كبير
        text_frame = tk.Frame(self.root, bg="#121212", padx=20, pady=10)
        text_frame.pack(fill=tk.BOTH, expand=True)

        self.text_area = tk.Text(
            text_frame,
            font=("Arial", 20),
            bg="#121212",
            fg="#FFFFFF",
            wrap=tk.WORD,
            bd=2,
            relief=tk.SOLID,
            padx=15,
            pady=15,
        )
        self.text_area.pack(fill=tk.BOTH, expand=True)

        # لوحة الأزرار الكبيرة
        controls_frame = tk.Frame(self.root, bg="#1E1E1E", pady=15)
        controls_frame.pack(fill=tk.X)

        btn_style = {
            "font": ("Arial", 13, "bold"),
            "bg": "#2D2D2D",
            "fg": "#FFFFFF",
            "activebackground": "#FFD700",
            "activeforeground": "#000000",
            "padx": 12,
            "pady": 10,
            "bd": 2,
            "cursor": "hand2",
        }

        tk.Button(
            controls_frame,
            text="📂 فتح (Ctrl+O)",
            command=self.open_file,
            **btn_style,
        ).pack(side=tk.LEFT, padx=6)
        tk.Button(
            controls_frame,
            text="⏮ السابق",
            command=self.prev_page,
            **btn_style,
        ).pack(side=tk.LEFT, padx=6)
        self.play_btn = tk.Button(
            controls_frame,
            text="▶ اقرأ / إيقاف (Space)",
            command=self.toggle_reading,
            **btn_style,
        )
        self.play_btn.pack(side=tk.LEFT, padx=6)
        tk.Button(
            controls_frame,
            text="⏭ التالي",
            command=self.next_page,
            **btn_style,
        ).pack(side=tk.LEFT, padx=6)

        # زر تفعيل/إيقاف الانتقال التلقائي
        self.auto_btn = tk.Button(
            controls_frame,
            text="🔄 تلقائي: مفعل (Ctrl+A)",
            command=self.toggle_auto_advance,
            font=("Arial", 13, "bold"),
            bg="#1B5E20",
            fg="#FFFFFF",
            activebackground="#FFD700",
            activeforeground="#000000",
            padx=12,
            pady=10,
            bd=2,
            cursor="hand2",
        )
        self.auto_btn.pack(side=tk.LEFT, padx=6)

        tk.Button(
            controls_frame,
            text="🐇 أسرع",
            command=self.increase_speed,
            **btn_style,
        ).pack(side=tk.LEFT, padx=4)
        tk.Button(
            controls_frame,
            text="🐢 أبطأ",
            command=self.decrease_speed,
            **btn_style,
        ).pack(side=tk.LEFT, padx=4)

    def _bind_shortcuts(self):
        self.root.bind("<Control-o>", lambda e: self.open_file())
        self.root.bind("<Control-O>", lambda e: self.open_file())
        self.root.bind("<Control-a>", lambda e: self.toggle_auto_advance())
        self.root.bind("<Control-A>", lambda e: self.toggle_auto_advance())
        self.root.bind("<space>", lambda e: self.toggle_reading())
        self.root.bind("<Right>", lambda e: self.next_page())
        self.root.bind("<Left>", lambda e: self.prev_page())
        self.root.bind("<Up>", lambda e: self.increase_speed())
        self.root.bind("<Down>", lambda e: self.decrease_speed())
        self.root.bind("<Escape>", lambda e: self.stop_reading())

    def toggle_auto_advance(self):
        """تبديل حالة القراءة المتواصلة بين الصفحات"""
        self.auto_advance = not self.auto_advance
        if self.auto_advance:
            self.auto_btn.config(text="🔄 تلقائي: مفعل (Ctrl+A)", bg="#1B5E20")
            msg = "تم تفعيل الانتقال التلقائي للصفحات"
        else:
            self.auto_btn.config(text="⏹ تلقائي: متوقف (Ctrl+A)", bg="#7F0000")
            msg = "تم إيقاف الانتقال التلقائي للصفحات"

        if not self.is_reading:
            self.speak_feedback(msg)

    def speak_feedback(self, message):
        """نطق تنبيه صوتي قصير للتوجيه"""
        self.stop_reading()
        session_id = self.read_session_id
        threading.Thread(
            target=self._run_tts, args=(message, False, session_id), daemon=True
        ).start()

    def _run_tts(self, text, is_book_page, session_id):
        """تشغيل محرك الصوت في خيط منفصل مع دعم الانتقال التلقائي"""
        completed_naturally = False
        try:
            engine = pyttsx3.init()
            self.active_engine = engine
            engine.setProperty("rate", self.speech_rate)

            for voice in engine.getProperty("voices"):
                if "arabic" in voice.name.lower() or "ar" in voice.id.lower():
                    engine.setProperty("voice", voice.id)
                    break

            engine.say(text)
            engine.runAndWait()

            # إذا لم يقم المستخدم بإيقاف القراءة يدوياً، فهذا يعني أن الصفحة انتهت بالكامل
            if self.read_session_id == session_id:
                completed_naturally = True

        except Exception as e:
            print(f"TTS Error: {e}")
        finally:
            if (
                is_book_page
                and completed_naturally
                and self.read_session_id == session_id
            ):
                self.is_reading = False
                # جدولة الانتقال للصفحة التالية بأمان داخل خيط الواجهة الرئيسي
                self.root.after(0, self._on_page_finished)

    def _on_page_finished(self):
        """يُستدعى تلقائياً فور انتهاء قراءة الصفحة الحالية"""
        if not self.auto_advance or not self.pages_text:
            return

        if self.current_page < len(self.pages_text) - 1:
            self.current_page += 1
            self.display_page()
            self.start_reading_current_page()
        else:
            self.speak_feedback("تمت قراءة الكتاب بالكامل. وصلت إلى النهاية.")

    def open_file(self):
        self.stop_reading()
        file_path = filedialog.askopenfilename(
            title="اختر كتاباً أو مستنداً",
            filetypes=[("PDF and Text", "*.pdf *.txt"), ("All Files", "*.*")],
        )
        if not file_path:
            return

        self.current_file = file_path
        self.pages_text = []

        try:
            if file_path.lower().endswith(".pdf"):
                reader = PdfReader(file_path)
                for page in reader.pages:
                    extracted = page.extract_text()
                    self.pages_text.append(
                        extracted.strip() if extracted else "صفحة فارغة"
                    )
            else:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                    chunk_size = 1500
                    self.pages_text = [
                        content[i : i + chunk_size]
                        for i in range(0, len(content), chunk_size)
                    ]

            if not self.pages_text:
                self.pages_text = ["لا يوجد نص قابل للقراءة في هذا الملف."]

            self.current_page = self.load_progress(file_path)
            if self.current_page >= len(self.pages_text):
                self.current_page = 0

            self.display_page()
            file_name = os.path.basename(file_path)
            self.speak_feedback(
                f"تم فتح {file_name}. صفحة {self.current_page + 1} من"
                f" {len(self.pages_text)}. اضغط مسافة للقراءة."
            )

        except Exception as e:
            messagebox.showerror("خطأ", f"تعذر فتح الملف:\n{e}")

    def display_page(self):
        if not self.pages_text:
            return
        self.text_area.config(state=tk.NORMAL)
        self.text_area.delete("1.0", tk.END)
        self.text_area.insert(tk.END, self.pages_text[self.current_page])
        self.text_area.config(state=tk.DISABLED)

        file_name = os.path.basename(self.current_file)
        self.status_label.config(
            text=(
                f"الملف: {file_name}  |  صفحة {self.current_page + 1} من"
                f" {len(self.pages_text)}  |  السرعة: {self.speech_rate}"
            )
        )
        self.save_progress()

    def start_reading_current_page(self):
        self.read_session_id += 1
        session_id = self.read_session_id
        self.is_reading = True
        text_to_read = self.pages_text[self.current_page]
        threading.Thread(
            target=self._run_tts,
            args=(text_to_read, True, session_id),
            daemon=True,
        ).start()

    def toggle_reading(self):
        if not self.pages_text:
            self.speak_feedback("يرجى فتح ملف أولاً بالضغط على كنترول O")
            return

        if self.is_reading:
            self.stop_reading()
        else:
            self.start_reading_current_page()

    def stop_reading(self):
        self.read_session_id += 1
        self.is_reading = False
        if self.active_engine:
            try:
                self.active_engine.stop()
            except Exception:
                pass

    def next_page(self):
        if not self.pages_text:
            return
        if self.current_page < len(self.pages_text) - 1:
            self.stop_reading()
            self.current_page += 1
            self.display_page()
            self.speak_feedback(f"صفحة {self.current_page + 1}")
        else:
            self.speak_feedback("وصلت إلى نهاية الكتاب")

    def prev_page(self):
        if not self.pages_text:
            return
        if self.current_page > 0:
            self.stop_reading()
            self.current_page -= 1
            self.display_page()
            self.speak_feedback(f"صفحة {self.current_page + 1}")
        else:
            self.speak_feedback("أنت في الصفحة الأولى")

    def increase_speed(self):
        self.speech_rate = min(300, self.speech_rate + 20)
        if self.pages_text:
            self.display_page()
        if not self.is_reading:
            self.speak_feedback(f"السرعة {self.speech_rate}")

    def decrease_speed(self):
        self.speech_rate = max(80, self.speech_rate - 20)
        if self.pages_text:
            self.display_page()
        if not self.is_reading:
            self.speak_feedback(f"السرعة {self.speech_rate}")

    def save_progress(self):
        if not self.current_file:
            return
        data = {}
        if os.path.exists(self.progress_file):
            try:
                with open(self.progress_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = {}
        data[self.current_file] = self.current_page
        with open(self.progress_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def load_progress(self, file_path):
        if os.path.exists(self.progress_file):
            try:
                with open(self.progress_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    return data.get(file_path, 0)
            except Exception:
                return 0
        return 0


if __name__ == "__main__":
    root = tk.Tk()
    app = AccessibleBookReader(root)
    root.mainloop()