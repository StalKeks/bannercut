import sys
FONT = "Helvetica Neue" if sys.platform == "darwin" else "Roboto"
import customtkinter as ctk


class Button(ctk.CTkButton):
    def __init__(self, master, **kwargs):
        if kwargs.get('text') != '':
            primary = kwargs.get('fg_color') in ('#4566d5', '#4566d5') or kwargs.get('text') == 'Применить'
            defaults = dict(fg_color='#4566d5' if primary else '#292b33',
                          hover_color='#5678e5' if primary else '#3c3e46',
                          corner_radius=12, height=40, font=(FONT, 12, 'bold'),
                          border_width=0, text_color='#ffffff' if primary else '#e2e4ec')
            for key,value in defaults.items():
                kwargs.setdefault(key,value)
        super().__init__(master, **kwargs)


class NumberSlider(ctk.CTkFrame):
    def __init__(self, master, minimum, maximum, value):
        super().__init__(master, fg_color='transparent')
        self.callback = None
        self.value = ctk.IntVar(value=int(value))
        self.label = ctk.CTkLabel(self, text=str(value), width=54, fg_color='#292b33', corner_radius=8)
        self.label.pack(side='right', padx=(12,0))
        self.slider = ctk.CTkSlider(self, from_=minimum, to=maximum, number_of_steps=maximum-minimum,
                                    variable=self.value, progress_color='#4566d5', button_color='#4566d5',
                                    button_hover_color='#d0bfff', command=self.changed)
        self.slider.pack(side='left', fill='x', expand=True, pady=12)

    def changed(self, value):
        self.label.configure(text=str(round(value)))
        if self.callback:self.callback()

    def get(self):return self.value.get()

    def set(self, value):
        self.slider.set(int(value))
        self.changed(int(value))
