from pathlib import Path
p=Path('design/plan_a_shorter_switch_loop.py');s=p.read_text(encoding='utf-8').replace("'C606':[91.6,75.7,0]}","'C606':[91.6,75.7,0],'C501':[70.6,28.5,0],'C601':[70.6,69.2,0]}")
s=s.replace("['L501','L601','C506','C606']","['L501','L601','C506','C606','C501','C601']")
p.write_text(s,encoding='utf-8')
