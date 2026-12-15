from pathlib import Path
p=Path('design');s=(p/'plan_four_c_gate_sw_trial.py').read_text(encoding='utf-8').replace("['C1','C2','C3','C4']","['C1']")
s=s.replace("if not found:failures.append", "if not found:\n   print('reachable',[(l,sum(k[0]==l for k in dist)) for l in range(3)],'via sites',[(xmin+k[2]*step,ymin+k[1]*step) for k in dist if not via_blocked[k[1],k[2]]][:15]);print('source',source,'target',target,'blocked source',blocked[source[0]][source[1],source[2]],'blocked target',blocked[target[0]][target[1],target[2]])\n  if not found:failures.append")
(p/'debug_c_gate_reachability.py').write_text(s,encoding='utf-8')
