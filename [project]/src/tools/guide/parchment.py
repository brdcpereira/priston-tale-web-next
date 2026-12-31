# Turns a pre-rendered map (1024x1024 32-bit TGA) into the ink-on-parchment drawing of the web
# "Mapa Guia" (web/guide.js):  python3 -I parchment.py field_map_hd.tga <name>.png [crop.json]
# The picture is cut to the land; crop.json gets {name: [x0,y0,x1,y1]}, the part of the map kept.
# The PNG has a 256-colour palette (8 ink levels x 32 paper tones), a third of the size of RGB.
import struct,zlib,random,sys,math,json,os
def box(W,H,v,r):
    out=v
    for axis in (0,1):
        src=out; out=[0.0]*(W*H)
        outer,inner,step,line=(H,W,1,W) if axis==0 else (W,H,W,1)
        for o in range(outer):
            base=o*line; acc=[0.0]
            for k in range(inner): acc.append(acc[-1]+src[base+k*step])
            for k in range(inner):
                a=max(0,k-r); b=min(inner,k+r+1)
                out[base+k*step]=(acc[b]-acc[a])/(b-a)
    return out
b=open(sys.argv[1],'rb').read(); W,H=struct.unpack('<HH',b[12:16]); top=b[17]&0x20
L=[];A=[]
for y in range(H):
    yy=y if top else H-1-y
    r=b[18+yy*W*4:18+(yy+1)*W*4]
    for x in range(W):
        bl,g,rd,a=r[x*4:x*4+4]
        A.append(a/255); L.append((0.3*rd+0.59*g+0.11*bl) if a>40 else 0.0)
fine=box(W,H,L,1); wide=box(W,H,L,5); shade=box(W,H,L,9)
alpha=box(W,H,A,2); halo=box(W,H,A,14)
random.seed(7)
def noise(cell):
    gw,gh=W//cell+2,H//cell+2
    g=[random.random() for _ in range(gw*gh)]
    out=[]
    for y in range(H):
        fy=y/cell; iy=int(fy); ty=fy-iy
        for x in range(W):
            fx=x/cell; ix=int(fx); tx=fx-ix
            i=iy*gw+ix
            out.append((g[i]*(1-tx)+g[i+1]*tx)*(1-ty)+(g[i+gw]*(1-tx)+g[i+gw+1]*tx)*ty)
    return out
n1=noise(90); n2=noise(7); jx=noise(11); jy=noise(13)
def gx(v,x,y): return v[y*W+min(W-1,x+1)]-v[y*W+max(0,x-1)]
def gy(v,x,y): return v[min(H-1,y+1)*W+x]-v[max(0,y-1)*W+x]
# cut away the empty paper around the land
xs=[x for x in range(W) if any(A[y*W+x]>0.15 for y in range(0,H,3))]
ys=[y for y in range(H) if any(A[y*W+x]>0.15 for x in range(0,W,3))]
M=W//25
x0,x1=max(0,min(xs,default=0)-M),min(W,max(xs,default=W-1)+M+1)
y0,y1=max(0,min(ys,default=0)-M),min(H,max(ys,default=H-1)+M+1)
rows=[]
paper=(214,186,128); ink=(58,38,22)
for y in range(y0,y1):
    line=bytearray()
    for x in range(x0,x1):
        i=y*W+x
        # hand wobble
        sx=min(W-1,max(0,int(x+(jx[i]-0.5)*5))); sy=min(H-1,max(0,int(y+(jy[i]-0.5)*5))); j=sy*W+sx
        edge=max(0.0,(wide[j]-fine[j]-4)/14)                       # dark details
        edge+=max(0.0,(math.hypot(gx(fine,sx,sy),gy(fine,sx,sy))-22)/40)  # sharp borders
        coast=min(1.0,math.hypot(gx(alpha,sx,sy),gy(alpha,sx,sy))*6) # outline of the land
        k=min(1.0,edge*0.85+coast)
        inside=alpha[i]
        tone=1.0+(n1[i]-0.5)*0.22+(n2[i]-0.5)*0.07
        if inside>0.5: tone*=0.90+0.16*(shade[i]/200)
        else:
            tone*=1.04-0.16*halo[i]
            if halo[i]>0.04 and (x+y*2)%13<2: k=max(k,0.28*min(1.0,halo[i]*2.5))  # hatching by the walls
        d=math.hypot((2*x-x0-x1)/(x1-x0),(2*y-y0-y1)/(y1-y0))
        tone*=1-max(0.0,d-0.75)*0.35
        line.append(int(k*7+0.5)*32+max(0,min(31,int((tone-0.6)*31/0.6+0.5))))
    rows.append(b'\0'+bytes(line))
PALETTE=bytes(max(0,min(255,int((paper[c]*(1-ki/7)+ink[c]*ki/7)*(0.6+ti*0.6/31))))
              for ki in range(8) for ti in range(32) for c in range(3))
ch=lambda t,d: struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))
open(sys.argv[2],'wb').write(b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',x1-x0,y1-y0,8,3,0,0,0))+ch(b'PLTE',PALETTE)+ch(b'IDAT',zlib.compress(b''.join(rows)))+ch(b'IEND',b''))
if len(sys.argv)>3:
    crops=json.load(open(sys.argv[3])) if os.path.exists(sys.argv[3]) else {}
    crops[os.path.splitext(os.path.basename(sys.argv[2]))[0]]=[round(v,5) for v in (x0/W,y0/H,x1/W,y1/H)]
    json.dump(crops,open(sys.argv[3],'w'),separators=(',',':'))
