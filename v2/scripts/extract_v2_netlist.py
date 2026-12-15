import json, sys

src = sys.argv[1] if len(sys.argv) > 1 else r'C:\Users\Moeka\.gemini\antigravity\brain\c2290183-06e2-4423-97ee-f3321bfd0151\.system_generated\steps\977\output.txt'
dst = r'e:\OpenCode\多口快充模块pcb设计\v2\project\v2_schematic_netlist.json'
data = json.load(open(src, encoding='utf-8'))['data']
print('drcCount:', data['drcCount'], 'compCount:', data['compCount'])
for d in data['drc']:
    print(' ', d)
with open(dst, 'w', encoding='utf-8') as f:
    json.dump(data['netlist'], f, ensure_ascii=False, indent=2)
print('Saved', dst)
