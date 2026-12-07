with open('gui.py', 'rb') as f:
    content = f.read()

content = content.replace(
    b'        ), foreground="gray").pack(anchor="w", pady=(8, 0))\n    def _add_road(self):',
    b'        ), foreground="gray").pack(anchor="w", pady=(8, 0))\n\n    def _add_road(self):'
)

with open('gui.py', 'wb') as f:
    f.write(content)
print('Fixed')