with open('gui.py', 'rb') as f:
    content = f.read()

# Fix the blank line issue
content = content.replace(
    b'            messagebox.showerror("Export Failed", str(e))\r\n \r\n# \xe2\x94\x80\xe2\x94\x80 Tab: Roads \xe2\x94\x80\xe2\x94\x80\n    def _tab_roads',
    b'            messagebox.showerror("Export Failed", str(e))\r\n\r\n# \xe2\x94\x80\xe2\x94\x80 Tab: Roads \xe2\x94\x80\xe2\x94\x80\r\n    def _tab_roads'
)

with open('gui.py', 'wb') as f:
    f.write(content)
print('Fixed')