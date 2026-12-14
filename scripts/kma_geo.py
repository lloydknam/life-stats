import math
# EPSG:5179 (Korea Unified CS, GRS80 TM)
A=6378137.0; F=1/298.257222101; K0=0.9996; LAT0=38.0; LON0=127.5; FE=1000000.0; FN=2000000.0
E2=F*(2-F); EP2=E2/(1-E2)
def _M(phi):
    return A*((1-E2/4-3*E2**2/64-5*E2**3/256)*phi-(3*E2/8+3*E2**2/32+45*E2**3/1024)*math.sin(2*phi)+(15*E2**2/256+45*E2**3/1024)*math.sin(4*phi)-(35*E2**3/3072)*math.sin(6*phi))
M0=_M(math.radians(LAT0))
def tm_forward(lat,lon):
    phi=math.radians(lat); lam=math.radians(lon-LON0)
    N=A/math.sqrt(1-E2*math.sin(phi)**2); T=math.tan(phi)**2; C=EP2*math.cos(phi)**2; Aa=lam*math.cos(phi)
    M=_M(phi)
    x=FE+K0*N*(Aa+(1-T+C)*Aa**3/6+(5-18*T+T*T+72*C-58*EP2)*Aa**5/120)
    y=FN+K0*(M-M0+N*math.tan(phi)*(Aa*Aa/2+(5-T+9*C+4*C*C)*Aa**4/24+(61-58*T+T*T+600*C-330*EP2)*Aa**6/720))
    return x,y
def tm_inverse(x,y):
    e1=(1-math.sqrt(1-E2))/(1+math.sqrt(1-E2))
    M=M0+(y-FN)/K0
    mu=M/(A*(1-E2/4-3*E2**2/64-5*E2**3/256))
    phi1=mu+(3*e1/2-27*e1**3/32)*math.sin(2*mu)+(21*e1**2/16-55*e1**4/32)*math.sin(4*mu)+(151*e1**3/96)*math.sin(6*mu)+(1097*e1**4/512)*math.sin(8*mu)
    N1=A/math.sqrt(1-E2*math.sin(phi1)**2); T1=math.tan(phi1)**2; C1=EP2*math.cos(phi1)**2
    R1=A*(1-E2)/(1-E2*math.sin(phi1)**2)**1.5; D=(x-FE)/(N1*K0)
    phi=phi1-(N1*math.tan(phi1)/R1)*(D*D/2-(5+3*T1+10*C1-4*C1*C1-9*EP2)*D**4/24+(61+90*T1+298*C1+45*T1*T1-252*EP2-3*C1*C1)*D**6/720)
    lam=(D-(1+2*T1+C1)*D**3/6+(5-2*C1+28*T1-3*C1*C1+8*EP2+24*T1*T1)*D**5/120)/math.cos(phi1)
    return math.degrees(phi), LON0+math.degrees(lam)
# KMA 격자 (람베르트 정형도법, 기상청 공식 변환식)
RE=6371.00877; GRID=5.0; SLAT1=30.0; SLAT2=60.0; OLON=126.0; OLAT=38.0; XO=43; YO=136
def kma_grid(lat,lon):
    d=math.pi/180; re=RE/GRID; s1=SLAT1*d; s2=SLAT2*d; ol=OLON*d; oa=OLAT*d
    sn=math.log(math.cos(s1)/math.cos(s2))/math.log(math.tan(math.pi*0.25+s2*0.5)/math.tan(math.pi*0.25+s1*0.5))
    sf=math.tan(math.pi*0.25+s1*0.5)**sn*math.cos(s1)/sn
    ro=re*sf/math.tan(math.pi*0.25+oa*0.5)**sn
    ra=re*sf/math.tan(math.pi*0.25+lat*d*0.5)**sn
    th=lon*d-ol
    if th>math.pi: th-=2*math.pi
    if th<-math.pi: th+=2*math.pi
    th*=sn
    return int(ra*math.sin(th)+XO+0.5), int(ro-ra*math.cos(th)+YO+0.5)
