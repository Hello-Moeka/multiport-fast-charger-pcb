"""Draw an area allocation, not a placed/routed PCB or a fit certificate."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

ROOT=Path(__file__).resolve().parent
im=Image.new('RGB',(1540,1710),'white'); d=ImageDraw.Draw(im)
def font(size):return ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',size)
def text(x,y,s,size=26,fill='#263747',anchor='mm'):
    d.multiline_text((x,y),s,font=font(size),fill=fill,anchor=anchor,align='center',spacing=12)
def xy(x,y):return (150+x*12,1430-y*12)
def box(x,y,w,h,fill):
    a=xy(x,y+h);b=xy(x+w,y)
    d.rectangle((*a,*b),fill=fill,outline='#617789',width=2)
text(770,65,'100×100mm 初步空间分区',42)
d.rectangle((*xy(0,100),*xy(100,0)),outline='#263747',width=4)
zones=[('C1 · 140W',2,66,36,32),('C2 · 140W',62,66,36,32),
       ('C3 · 140W',2,32,36,32),('C4 · 140W',62,32,36,32),
       ('A1 · 默认配置',2,8,36,22),('A2 · 默认配置',62,8,36,22)]
for label,x,y,w,h in zones:
    box(x,y,w,h,'#dbeaff' if label.startswith('C') else '#d7f1e4')
    text(*xy(x+w/2,y+h/2-2),label,30)
    box(x+3,y+h-10,11,7,'white');text(*xy(x+8.5,y+h-6.5),'USB',20)
    text(*xy(x+w/2,y+3),'含本支路保护及滤波',20)
box(40,8,20,61,'#fff1c9');text(*xy(50,39),'输入母线\n主输入保护\n储能 / 风道\n空间预留',25)
box(40,71,20,27,'#ede1f7');text(*xy(50,84),'12V 辅助\n风扇接口',25)
box(40,.5,20,6,'#e4e7eb');text(*xy(50,3.5),'DC IN',22)
d.line((150,1480,1350,1480),fill='#263747',width=2)
for x in [150,1350]:d.line((x,1465,x,1495),fill='#263747',width=2)
text(750,1515,'100 mm',23)
text(67,830,'100\nmm',23)
text(770,1585,'非 PCB 布局：尚未放入全部真实封装，未证实可布通或热性能达标。',25,fill='#9b3434')
text(770,1640,'接口均顶插；安装孔、返修间距、散热器与风道需在正式布局中验证。',23)
im.save(ROOT/'100mm_area_allocation.png')
c=canvas.Canvas(str(ROOT/'100mm_area_allocation.pdf'),pagesize=(462,513))
c.drawImage(ImageReader(im),0,0,width=462,height=513);c.showPage();c.save()
print('Saved area allocation (not PCB layout).')
