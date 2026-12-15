"""An area allocation drawing, not a placed/routed PCB or a fit certificate."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
from matplotlib.font_manager import FontProperties

ROOT=Path(__file__).resolve().parent
font=FontProperties(fname='C:/Windows/Fonts/msyh.ttc')
fig,ax=plt.subplots(figsize=(8,8.8),layout='constrained')
ax.add_patch(Rectangle((0,0),100,100,fill=False,lw=2,color='#263747'))
zones=[('C1 · 140W',2,66,36,32),('C2 · 140W',62,66,36,32),
       ('C3 · 100W',2,32,36,32),('C4 · 100W',62,32,36,32),
       ('A1 · 22.5W',2,8,36,22),('A2 · 22.5W',62,8,36,22)]
for label,x,y,w,h in zones:
    color='#dbeaff' if label.startswith('C') else '#d7f1e4'
    ax.add_patch(Rectangle((x,y),w,h,facecolor=color,edgecolor='#617789',lw=1))
    ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=11)
    ax.add_patch(Rectangle((x+3,y+h-10),11,7,facecolor='white',edgecolor='#617789',ls='--'))
    ax.text(x+8.5,y+h-6.5,'USB',ha='center',va='center',fontsize=7)
ax.add_patch(Rectangle((40,8),20,61,facecolor='#fff1c9',edgecolor='#9f843e'))
ax.text(50,39,'输入母线\n六路支路保护\n本地储能\n空间预留',fontproperties=font,ha='center',va='center',fontsize=10,linespacing=1.9)
ax.add_patch(Rectangle((40,71),20,27,facecolor='#ede1f7',edgecolor='#9772af'))
ax.text(50,84,'12V 辅助\n风扇接口',fontproperties=font,ha='center',va='center',fontsize=10)
ax.add_patch(Rectangle((40,0.5),20,6,facecolor='#e4e7eb',edgecolor='#617789'))
ax.text(50,3.5,'DC IN',ha='center',va='center',fontsize=9)
ax.annotate('',xy=(100,-4),xytext=(0,-4),arrowprops={'arrowstyle':'<->','color':'#263747'})
ax.text(50,-7,'100 mm',ha='center',va='center')
ax.annotate('',xy=(-4,100),xytext=(-4,0),arrowprops={'arrowstyle':'<->','color':'#263747'})
ax.text(-7,50,'100 mm',ha='center',va='center',rotation=90)
ax.set_xlim(-12,104); ax.set_ylim(-12,104); ax.set_aspect('equal'); ax.axis('off')
fig.suptitle('100×100mm 初步空间分区',fontproperties=font,fontsize=17,fontweight='bold')
fig.text(0.5,0.022,'非 PCB 布局：尚未放入全部真实封装，未证实可布通或热性能达标。\n接口均顶插；安装孔、焊接返修、散热器和风道需在正式布局中验证。',
         fontproperties=font,ha='center',fontsize=9,color='#9b3434',linespacing=1.7)
fig.savefig(ROOT/'100mm_area_allocation.png',dpi=160,bbox_inches='tight',pad_inches=0.3)
fig.savefig(ROOT/'100mm_area_allocation.pdf',bbox_inches='tight',pad_inches=0.3)
print('Saved independent area allocation drawing (not a PCB layout).')
