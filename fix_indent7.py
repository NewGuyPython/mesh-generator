with open('gui.py', 'rb') as f:
    content = f.read()

content = content.replace(
    b'            messagebox.showerror("Export Failed", str(e))\n\n# \xe2\x94\x80\xe2\x94\x80 Tab: Roads \xe2\x94\x80\xe2\x94\x80\n    def _tab_roads(self, nb):',
    b'            messagebox.showerror("Export Failed", str(e))\n\n    # \xe2\x94\x80\xe2\x94\x80 Tab: Roads \xe2\x94\x80\xe2\x94\x80\n    def _tab_roads(self, nb):'
)

with open('gui.py', 'wb') as f:
    f.write(content)
print('Fixed')