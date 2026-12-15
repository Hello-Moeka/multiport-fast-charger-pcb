from pathlib import Path
p=Path('design');src=(p/'scan_filter_caps_near_ic.py').read_text(encoding='utf-8')
src=src.replace("if c['layer']==2:shape=affinity.scale(shape,xfact=1,yfact=-1,origin=(0,0))","if c['layer']==2 and x is None:shape=affinity.scale(shape,xfact=1,yfact=-1,origin=(0,0))")
src=src.replace("if z['layer']==2 and z['des']!=des","if z['layer']==1 and z['des']!=des").replace("if 2 in z['layers'] and z['net']!=q['net']","if 1 in z['layers'] and z['net']!=q['net']")
old="shape=affinity.translate(affinity.rotate(affinity.translate(q['shape'],-c['x']*.0254,-c['y']*.0254),rotation-c['rotation'],origin=(0,0)),x,y)"
new="shape=affinity.translate(affinity.rotate(affinity.scale(affinity.rotate(affinity.translate(q['shape'],-c['x']*.0254,-c['y']*.0254),-c['rotation'],origin=(0,0)),xfact=1,yfact=-1,origin=(0,0)),rotation,origin=(0,0)),x,y)"
assert old in src;src=src.replace(old,new).replace('filter_caps_near_ic_candidates.json','filter_caps_front_candidates.json').replace("'candidates':candidates[:12]","'candidates':candidates[:24]")
(p/'scan_filter_caps_front.py').write_text(src,encoding='utf-8')
