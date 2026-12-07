with open('gui.py', 'rb') as f:
    content = f.read()

# Fix the empty line - it should have 8 spaces
lines = content.split(b'\n')
lines[2515] = b'        '  # 8 spaces for the blank line
content = b'\n'.join(lines)

with open('gui.py', 'wb') as f:
    f.write(content)
print('Fixed')