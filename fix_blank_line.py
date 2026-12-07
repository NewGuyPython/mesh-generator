with open('gui.py', 'rb') as f:
    content = f.read()

lines = content.split(b'\n')
# Line 2516 (index 2515 in 0-indexed) is the blank line - should have 8 spaces
lines = content.split(b'\n')
lines[2515] = b'        '  # 8 spaces
content = b'\n'.join(lines)

with open('gui.py', 'wb') as f:
    f.write(content)
print('Fixed')