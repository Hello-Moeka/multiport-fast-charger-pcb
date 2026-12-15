"""TPS2663 Rev G Eq 2/3. Capacitive load only; no loaded-startup proof."""
import json
from pathlib import Path
root=Path(__file__).resolve().parent
# Each branch: protection output 100u + 2.2u; converter input
# 2x220u polymer + 2x10u ceramic + 0.1u local bypass.
c_nominal=(100+2.2+2*220+2*10+0.1)*1e-6
c_max=c_nominal*1.2  # conservative 20% for all parts, before DC bias
cases=[]
for cd_nf in (22,100):
 for vin in (30.4,32,33.6):
  t=20.8e3*vin*cd_nf*1e-9
  for label,c in [('nominal',c_nominal),('conservative_plus20percent',c_max)]:
   i=c*vin/t
   cases.append(dict(CdVdt_nF=cd_nf,installed=cd_nf==22,VIN_V=vin,cap_condition=label,
                     branch_input_uF=c*1e6,ramp_ms=t*1e3,
                     capacitive_inrush_A=i,six_branch_capacitive_A=6*i,
                     average_efuse_power_W=0.5*vin*i,efuse_charge_energy_J=0.5*c*vin**2))
result=dict(status='capacitance_only_estimate_not_SOA_signoff',installed_CdVdt_nF=22,cases=cases,
 limitations=['Output capacitors charged through active converters are omitted',
              'Attached load/default output can start before the input ramp ends',
              'Slower 100nF ramp is comparison only and is not installed',
              'Power/time thermal regulation, current limiting, supply loop and cable inductance require further analysis and tests'])
(root/'startup_capacitance_budget.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print('Per branch input capacitance',round(c_nominal*1e6,1),'uF')
print(json.dumps(next(c for c in cases if c['VIN_V']==32 and c['installed'] and c['cap_condition']=='nominal')))
