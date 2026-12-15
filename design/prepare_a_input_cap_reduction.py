import json
from pathlib import Path
p=Path(__file__).resolve().parent
s=(p/'inspect_a_inductors_before_replace.js').read_text(encoding='utf-8').replace("['L501','336dddd7ed6f08e7'],['L601','5aaa1f0dca3305ce']", "['C502','336dddd7ed6f08e7'],['C602','5aaa1f0dca3305ce']")
(p/'inspect_a_input_caps_before_remove.js').write_text(s,encoding='utf-8')
delta=32/(4*22e-6*.8*.7*110000)
rms=(5**2/4+delta**2/24)**.5
out={'change':'Each Type-A input bulk 2x220uF to 1x220uF; retain both 10uF/50V MLCCs and IC bypass','reference_input_bulk_uF':100,'retained_nominal_uF':220,'retained_minus20pct_uF':176,'capacitor_ripple_rating_A_105C_100kHz':3.5,'worst_buck_cap_rms_screen_A':rms,'method':'sqrt(Iout^2*D*(1-D)+D*deltaIpp^2/12), conservatively screened with D=0.5 and maximum deltaIpp','limitations':['Switching edge current belongs to local ceramics, not long bulk leads','Source wiring/input startup droop and ripple require prototype measurement','Actual ripple sharing depends on ESR, ESL and layout; ratings alone do not verify transient response','No output bank capacitance removed']}
(p/'a_input_bulk_reduction_calculation.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('Prepared capacitor removal inspection; worst RMS screen',round(rms,3),'A vs 3.5 A rating')
