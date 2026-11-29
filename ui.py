import customtkinter as ctk


class Button(ctk.CTkButton):
    def __init__(self, master, **kwargs):
        if kwargs.get('text') != '':
            primary = kwargs.get('fg_color') in ('#8b5cf6', '#7954d9') or kwargs.get('text') == 'Применить'
            defaults = dict(fg_color='#8b5cf6' if primary else '#242b3c',
                          hover_color='#a078fa' if primary else '#343f58',
                          corner_radius=12, height=40, font=('Segoe UI', 12, 'bold'),
                          border_width=0, text_color='#f0edf9')
            for key,value in defaults.items():
                kwargs.setdefault(key,value)
        super().__init__(master, **kwargs)


class NumberSlider(ctk.CTkFrame):
    def __init__(self, master, minimum, maximum, value):
        super().__init__(master, fg_color='transparent')
        self.callback = None
        self.value = ctk.IntVar(value=int(value))
        self.label = ctk.CTkLabel(self, text=str(value), width=54, fg_color='#242b3c', corner_radius=8)
        self.label.pack(side='right', padx=(12,0))
        self.slider = ctk.CTkSlider(self, from_=minimum, to=maximum, number_of_steps=maximum-minimum,
                                    variable=self.value, progress_color='#8b5cf6', button_color='#bda6ff',
                                    button_hover_color='#d0bfff', command=self.changed)
        self.slider.pack(side='left', fill='x', expand=True, pady=12)

    def changed(self, value):
        self.label.configure(text=str(round(value)))
        if self.callback:self.callback()

    def get(self):return self.value.get()

    def set(self, value):
        self.slider.set(int(value))
        self.changed(int(value))
