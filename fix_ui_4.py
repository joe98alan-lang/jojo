with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add toast notification method after _show_page
old_show_page_end = '''            try:
                if n == name:
                    btn.configure(fg_color="#26262B", text_color="#0A84FF",
                                  border_width=1, border_color="#0A84FF")
                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6",
                                  border_width=0)
            except Exception:  # noqa: BLE001
                pass

    # ================= CREATE ================='''

new_show_page_end = '''            try:
                if n == name:
                    btn.configure(fg_color="#26262B", text_color="#0A84FF",
                                  border_width=1, border_color="#0A84FF")
                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6",
                                  border_width=0)
            except Exception:  # noqa: BLE001
                pass

    # Toast notification system (top-right, auto-dismiss)
    def _toast(self, message: str, kind: str = "info", duration: int = 3000):
        """Show a toast notification. kind: info|success|warning|error"""
        colors = {
            "info": ("#1E1E22", "#0A84FF"),
            "success": ("#1A2E1A", "#22C55E"),
            "warning": ("#2E2A1A", "#F59E0B"),
            "error": ("#2E1A1A", "#EF4444"),
        }
        bg, accent = colors.get(kind, colors["info"])
        
        toast = ctk.CTkFrame(self, fg_color=bg, corner_radius=10,
                             border_width=1, border_color=accent)
        # Position top-right
        toast.place(relx=1.0, rely=0.0, anchor="ne", x=-16, y=16)
        
        ctk.CTkLabel(toast, text=message, font=ctk.CTkFont(size=13),
                     text_color="#F2F2F5", padx=16, pady=10).pack()
        
        # Animate in
        toast.lift()
        
        # Auto-dismiss
        def dismiss():
            try:
                toast.destroy()
            except Exception:
                pass
        self.after(duration, dismiss)

    # ================= CREATE ================='''

content = content.replace(old_show_page_end, new_show_page_end)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added toast notification system')