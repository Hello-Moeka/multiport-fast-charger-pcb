from pathlib import Path
p=Path('design/plan_sw_power_four_c.py');s=p.read_text(encoding='utf-8').replace("buffer(1.5 if kind=='HS' else .4","buffer(2.2 if kind=='HS' else .4").replace('math.ceil(xmin/.7),math.floor(xmax/.7)+1','math.ceil(xmin/.15),math.floor(xmax/.15)+1').replace('math.ceil(ymin/.7),math.floor(ymax/.7)+1','math.ceil(ymin/.15),math.floor(ymax/.15)+1').replace('x,y=ix*.7,iy*.7','x,y=ix*.15,iy*.15')
s=s.replace("if any(not(o['des']==f'Q{i*100+2}' and o.get('number')=='8' and o['shape'].area>10) for o in touched):continue", "if any(not((o['des']==f'Q{i*100+2}' and o.get('number')=='8' and o['shape'].area>10) or (o['des']==f'Q{i*100+1}' and o.get('number') in ['1','2','3'] and kind=='HS')) for o in touched):continue")
s=s.replace('vias=candidates[:9]\n  if len(vias)<9:', "vias=[]\n  for xy in candidates:\n   if all(math.dist(xy,v)>=.65 for v in vias):vias.append(xy)\n   if len(vias)>=9:break\n  if len(vias)<(4 if kind=='HS' else 6):")
p.write_text(s,encoding='utf-8')
