from pathlib import Path
p=Path('design/plan_six_vout_filters.py');s=p.read_text(encoding='utf-8').replace('Polygon,Point,LineString','Polygon,Point,LineString,box').replace('.simplify(.001,preserve_topology=True)','.intersection(box(.5,.5,97.5,95.5)).simplify(.001,preserve_topology=True)');p.write_text(s,encoding='utf-8')
