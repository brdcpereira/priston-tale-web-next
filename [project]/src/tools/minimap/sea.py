# repaints the sea of the pre-rendered maps: smooth, darker away from the shore, soft outer edge
import struct,sys
from array import array

def chamfer(W,H,zero):
    INF=10**6
    d=array('i',(0 if z else INF for z in zero))
    for y in range(H):
        o=y*W
        for x in range(W):
            i=o+x; v=d[i]
            if v:
                if x and d[i-1]+3<v: v=d[i-1]+3
                if y:
                    if d[i-W]+3<v: v=d[i-W]+3
                    if x and d[i-W-1]+4<v: v=d[i-W-1]+4
                    if x<W-1 and d[i-W+1]+4<v: v=d[i-W+1]+4
                d[i]=v
    for y in range(H-1,-1,-1):
        o=y*W
        for x in range(W-1,-1,-1):
            i=o+x; v=d[i]
            if v:
                if x<W-1 and d[i+1]+3<v: v=d[i+1]+3
                if y<H-1:
                    if d[i+W]+3<v: v=d[i+W]+3
                    if x<W-1 and d[i+W+1]+4<v: v=d[i+W+1]+4
                    if x and d[i+W-1]+4<v: v=d[i+W-1]+4
                d[i]=v
    return d

def box(W,H,v,r):
    # summed-area mean of v over (2r+1)^2
    S=array('q',[0])*((W+1)*(H+1))
    for y in range(H):
        row=0; o=(y+1)*(W+1); p=y*(W+1)
        for x in range(W):
            row+=v[y*W+x]; S[o+x+1]=S[p+x+1]+row
    out=array('d',[0.0])*(W*H)
    for y in range(H):
        a=max(0,y-r); b=min(H,y+r+1)
        for x in range(W):
            c=max(0,x-r); d=min(W,x+r+1)
            out[y*W+x]=(S[b*(W+1)+d]-S[a*(W+1)+d]-S[b*(W+1)+c]+S[a*(W+1)+c])/((b-a)*(d-c))
    return out

def sea(src,dst):
    data=bytearray(open(src,'rb').read())
    W,H=struct.unpack('<HH',data[12:16]); n=W*H
    B=data[18::4][:n]; G=data[19::4][:n]; R=data[20::4][:n]; A=data[21::4][:n]
    blue=bytearray(1 if A[i]>40 and G[i]>95 and B[i]>110 and R[i]*4<G[i]*3 and B[i]*20>=G[i]*19 else 0 for i in range(n))
    near=box(W,H,blue,3)
    wat=bytearray(1 if near[i]>0.55 and A[i]>40 else 0 for i in range(n))
    # keep large bodies only: blue roofs, lamps and crystals stay as they are
    seen=bytearray(n)
    for s in range(n):
        if not wat[s] or seen[s]: continue
        seen[s]=1; comp=[s]; k=0
        while k<len(comp):
            i=comp[k]; k+=1; x=i%W
            for j in (i-W,i+W,i-1 if x else -1,i+1 if x<W-1 else -1):
                if 0<=j<n and wat[j] and not seen[j]: seen[j]=1; comp.append(j)
        if len(comp)<3000:
            for i in comp: wat[i]=0
    m=sum(wat) or 1
    mean=[sum(c[i] for i in range(n) if wat[i])/m for c in (B,G,R)]
    land=chamfer(W,H,bytearray(1 if (A[i]>40 and not wat[i]) else 0 for i in range(n)))
    void=bytearray(1 if A[i]<=40 else 0 for i in range(n))
    for x in range(W): void[x]=1; void[(H-1)*W+x]=1
    for y in range(H): void[y*W]=1; void[y*W+W-1]=1
    edge=chamfer(W,H,void)
    land=box(W,H,array('i',(min(v,600) for v in land)),14)
    edge=box(W,H,array('i',(min(v,600) for v in edge)),14)
    soft=[box(W,H,bytearray(c[i] if wat[i] else int(mean[k]) for i in range(n)),6) for k,c in enumerate((B,G,R))]
    cover=box(W,H,wat,1)
    for i in range(n):
        if not wat[i]: continue
        t=min(1.0,land[i]/3/90.0); t=t*t*(3-2*t)
        light=1.12-0.36*t
        foam=max(0.0,1-land[i]/3/5.0)*0.45
        mix=cover[i]
        for k,c in enumerate((B,G,R)):
            v=mean[k]*light+(soft[k][i]-mean[k])*0.6
            v+=(235-v)*foam
            v=v*mix+c[i]*(1-mix)
            data[18+i*4+k]=max(0,min(255,int(v)))
        data[18+i*4+3]=int(A[i]*min(1.0,edge[i]/3/56.0))
    open(dst,'wb').write(data)
    return sum(wat)*100//n

if __name__=='__main__': print(sys.argv[1].split('/')[-1],sea(sys.argv[1],sys.argv[2]),'% water')
