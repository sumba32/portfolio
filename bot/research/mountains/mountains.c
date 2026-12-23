// Realistic mountains whose peaks are the example plan. gcc -O3 -march=native -ffast-math -fopenmp mtn.c -lm
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define NX 2700
#define NZ 1250
#define X0 -4.0f
#define DX 0.00667f
#define Z0 -1.2f
static float *H,*A; typedef struct{float x,y,z;}V;
static float SH[3][11]; // share: us, bond, intl at each step
static const float RZ[3]={5.3f,2.75f,.75f}, KP=1.72f/60;
static float cl(float v,float a,float b){return v<a?a:v>b?b:v;} static float sm(float a,float b,float v){v=cl((v-a)/(b-a),0,1);return v*v*(3-2*v);} static float mx(float a,float b,float t){return a+(b-a)*t;}
static unsigned hs(int x,int y,int s){unsigned h=x*374761393u+y*668265263u+s*2246822519u;h=(h^(h>>13))*1274126177u;return h^(h>>16);} static float rn(int x,int y,int s){return (hs(x,y,s)&0xffffff)/16777215.f;}
static float vn(float x,float y,int s){int i=floorf(x),j=floorf(y);float u=x-i,v=y-j;u=u*u*u*(u*(u*6-15)+10);v=v*v*v*(v*(v*6-15)+10);return mx(mx(rn(i,j,s),rn(i+1,j,s),u),mx(rn(i,j+1,s),rn(i+1,j+1,s),u),v)*2-1;}
static float gn(float x,float y,int s){int i=floorf(x),j=floorf(y);float u=x-i,v=y-j,r[4];for(int k=0;k<4;k++){int a=i+(k&1),b=j+(k>>1);float t=rn(a,b,s)*6.2832f;r[k]=cosf(t)*(x-a)+sinf(t)*(y-b);}u=u*u*u*(u*(u*6-15)+10);v=v*v*v*(v*(v*6-15)+10);return mx(mx(r[0],r[1],u),mx(r[2],r[3],u),v)*1.5f;}
static float fbm(float x,float y,int o,int s){float a=.5f,r=0;for(int i=0;i<o;i++){r+=a*gn(x,y,s+i);float t=x*1.6f+y*1.2f;y=-x*1.2f+y*1.6f;x=t;a*=.5f;}return r;}
static float rdg(float x,float y,int o,int s){float a=.5f,r=0,w=1;for(int i=0;i<o;i++){float n=1-fabsf(gn(x,y,s+i));n*=n;n*=w;w=cl(n*1.6f,0,1);r+=a*n;float t=x*1.6f+y*1.2f;y=-x*1.2f+y*1.6f;x=t;a*=.5f;}return r;}
static float share(int r,float x){x=cl(x,0,10);int i=x>=10?9:(int)x;return mx(SH[r][i],SH[r][i+1],x-i);}
// the crest: a summit at every whole step, saddles between them
static float crest(int r,float x){int i=floorf(x);float u=x-i;float a=share(r,i),b=share(r,i+1);float dip=(.74f+.14f*rn(i,r,91))*(r==1?.9f:1);float s=(a+b)/2*dip;float t=u<.5f?u*2:(1-u)*2;float base=u<.5f?a:b;float p=powf(1-t,1.25f);float jag=.05f*rdg(x*3.1f,r*7.3f,4,17)*(1-p)*base;return (s+(base-s)*p+jag)*KP;}
static float at(const float*F,float x,float z){float u=(x-X0)/DX,v=(z-Z0)/DX;u=cl(u,0,NX-1.01f);v=cl(v,0,NZ-1.01f);int i=u,j=v;u-=i;v-=j;const float*p=F+j*NX+i;return mx(mx(p[0],p[1],u),mx(p[NX],p[NX+1],u),v);}
static float smx(float a,float b,float k){float q=fmaxf(k-fabsf(a-b),0);return fmaxf(a,b)+q*q/(4*k);}
static float mass(float x,float z,float px,float pz,float h,float R,int s){ // one mountain: sharp arms run out from the summit, hollows between them
 float dx=x-px,dz=(z-pz)*.92f,d=sqrtf(dx*dx+dz*dz)+1e-4f;if(d>R*3.2f)return 0;
 float wx=.20f*fbm(x*1.7f,z*1.7f,4,s)*sm(0,.5f,d),wz=.20f*fbm(x*1.7f+7,z*1.7f,4,s+4)*sm(0,.5f,d);dx+=wx;dz+=wz;d=sqrtf(dx*dx+dz*dz)+1e-4f;float th=atan2f(dz,dx);
 int n=4+hs(s,3,1)%2;float ph=rn(s,5,2)*6.28f;float arm=fabsf(sinf((th*n+ph)*.5f+.35f*gn(d*2.3f,s*1.7f,s+9)));arm=1-arm; // 1 on an arm
 float r=R*(.62f+.62f*powf(arm,1.35f)*(.75f+.5f*rn((int)((th+3.2f)*n/6.283f),s,6)));float q=d/r;
 return h*(q<1?powf(1-q,1.18f)*.86f+.14f*expf(-q*2.2f):.14f*expf(-q*2.2f));}
static void terrain(){
#pragma omp parallel for schedule(dynamic,8)
 for(int j=0;j<NZ;j++)for(int i=0;i<NX;i++){float x=X0+i*DX,z=Z0+j*DX,h=0;
  for(int r=0;r<3;r++){for(int k=(int)floorf(x)-2;k<=(int)floorf(x)+3;k++){float H0=share(r,k)*KP;int s=1000+r*97+k*13;float px=k+.34f*(rn(k,r,3)-.5f),pz=RZ[r]+.6f*(rn(k,r,4)-.5f);
     float Rr=mx(.80f,1.30f,H0/1.72f)*(.86f+.42f*rn(k,r,7));h=smx(h,mass(x,z,px,pz,H0,Rr*1.2f,s),.05f);{float hx=px+(rn(s,8,2)>.5f?1:-1)*(.36f+.16f*rn(s,9,2));h=smx(h,mass(x,z,hx,pz+.3f*(rn(s,9,3)-.5f),H0*(.70f+.16f*rn(s,9,4)),Rr,s+77),.05f);}
     for(int t=0;t<4;t++){float a=rn(s,t,11)*6.283f,d=(.30f+.42f*rn(s,t,12));float qx=px+cosf(a)*d*1.05f,qz=pz-fabsf(sinf(a))*d*1.15f-.05f;h=smx(h,mass(x,z,qx,qz,H0*(.70f-.45f*(d-.3f)-.12f*rn(s,t,13)),Rr*.72f,s+t+31),.045f);}}
   float zc=RZ[r]+.2f*gn(x*.9f,r*9.1f,5),ad=fabsf(z-zc);h=smx(h,share(r,x)*KP*(.58f+.12f*gn(x*2.1f,r,14))*expf(-ad*1.7f),.06f);}
  h*=1+.16f*(rdg(x*2.6f,z*2.6f,5,60)-.5f)*sm(.05f,.4f,h);h+=.05f*fbm(x*2.2f,z*2.2f,6,66)*sm(0,.4f,h)+.03f*rdg(x*6,z*6,5,71)*sm(.02f,.3f,h);
  H[j*NX+i]=h;}
}
static void erode(int n,int seed){ // droplets carry rock downhill and leave gullies behind
 const int R=3;float w[49],sw=0;int o[49],nw=0;for(int y=-R;y<=R;y++)for(int x=-R;x<=R;x++){float d=sqrtf(x*x+y*y);if(d<R){w[nw]=R-d;sw+=w[nw];o[nw++]=y*NX+x;}}for(int i=0;i<nw;i++)w[i]/=sw;
 unsigned s=seed*7919+1;float S=1/DX;for(int k=0;k<n;k++){s^=s<<13;s^=s>>17;s^=s<<5;float px=5+(s%100000)/1e5f*(NX-11);s^=s<<13;s^=s>>17;s^=s<<5;float py=5+(s%100000)/1e5f*(NZ-11);float dx=0,dy=0,v=1,wa=1,sed=0;
  for(int l=0;l<70;l++){int i=px,j=py;float u=px-i,q=py-j;float*p=H+j*NX+i;float a=p[0]*S,b=p[1]*S,c=p[NX]*S,d=p[NX+1]*S;float gx=(b-a)*(1-q)+(d-c)*q,gy=(c-a)*(1-u)+(d-b)*u,h=a*(1-u)*(1-q)+b*u*(1-q)+c*(1-u)*q+d*u*q;
   dx=dx*.08f-gx*.92f;dy=dy*.08f-gy*.92f;float n2=sqrtf(dx*dx+dy*dy);if(n2<1e-6f)break;dx/=n2;dy/=n2;px+=dx;py+=dy;if(px<5||py<5||px>NX-6||py>NZ-6)break;
   int i2=px,j2=py;float u2=px-i2,q2=py-j2;float*p2=H+j2*NX+i2;float h2=(p2[0]*(1-u2)*(1-q2)+p2[1]*u2*(1-q2)+p2[NX]*(1-u2)*q2+p2[NX+1]*u2*q2)*S,dh=h2-h;
   float cap=fmaxf(-dh,.01f)*v*wa*5.5f;if(sed>cap||dh>0){float am=dh>0?fminf(dh,sed):(sed-cap)*.28f;sed-=am;am/=S;p[0]+=am*(1-u)*(1-q);p[1]+=am*u*(1-q);p[NX]+=am*(1-u)*q;p[NX+1]+=am*u*q;}
   else{float am=fminf((cap-sed)*.26f,-dh);for(int z=0;z<nw;z++)p[o[z]]-=am*w[z]/S;sed+=am;}
   v=sqrtf(fmaxf(0,v*v-dh*3.5f));if(v>6)v=6;wa*=.985f;}}
}
static void fixpeaks(){ // after erosion, bring every summit back to its exact share
 for(int it=0;it<4;it++){static float c[3][24];for(int r=0;r<3;r++)for(int k=-4;k<14;k++){float m=0;for(float x=k-.22f;x<=k+.22f;x+=DX)for(float z=RZ[r]-.75f;z<=RZ[r]+.75f;z+=DX)m=fmaxf(m,at(H,x,z));c[r][k+4]=share(r,k)*KP/fmaxf(m,.02f);}
#pragma omp parallel for
 for(int j=0;j<NZ;j++)for(int i=0;i<NX;i++){float x=X0+i*DX,z=Z0+j*DX,q=0,s=0;int k=floorf(x);float u=sm(0,1,x-k);k=(int)cl(k,-4,12);for(int r=0;r<3;r++){float d=(z-RZ[r])/.9f,w=expf(-d*d*1.4f)+1e-5f;q+=w*mx(c[r][k+4],c[r][k+5],u);s+=w;}H[j*NX+i]*=q/s;}}
}
static int W,HT;static float CX=5,CY=1.25f,CZ=-15.5f,F; static V*GP,*GN;static float*GA;
static V nrm(float x,float z,float e){V n={at(H,x-e,z)-at(H,x+e,z),2*e,at(H,x,z-e)-at(H,x,z+e)};float l=1/sqrtf(n.x*n.x+n.y*n.y+n.z*n.z);n.x*=l;n.y*=l;n.z*=l;return n;}
static float HY; // horizon row fraction
static void gbuf(){
#pragma omp parallel for schedule(dynamic,4)
 for(int c=0;c<W;c++){ // walk each column front to back: every row is met once
  for(int r=HT-1;r>=0;r--)GP[r*W+c].z=1e9f;int row=HT-1;float sx=(c+.5f-W*.5f)/F;float z=-1.1f;while(row>=0&&z<7.0f){float D=z-CZ,x=CX+sx*D,h=at(H,x,z);float y=HY*HT-(h-CY)/D*F;
    if(y<row+.5f){float zp=z-.0035f,Dp=zp-CZ;int first=1;while(row>=0&&y<row+.5f){float ry=-(row+.5f-HY*HT)/F;float a=zp,b=z;for(int k=0;k<10;k++){float q=(a+b)/2,Dq=q-CZ;if(at(H,CX+sx*Dq,q)>CY+ry*Dq)b=q;else a=q;}V p={CX+sx*(b-CZ),at(H,CX+sx*(b-CZ),b),b};GP[row*W+c]=p;row--;first=0;}}
    z+=.0035f;}}
#pragma omp parallel for schedule(dynamic,8)
 for(int r=0;r<HT;r++)for(int c=0;c<W;c++){V p=GP[r*W+c];if(p.z>1e8f)continue;V a=nrm(p.x,p.z,.0115f),b=nrm(p.x,p.z,.034f);V n={a.x*.75f+b.x*.25f,a.y*.75f+b.y*.25f,a.z*.75f+b.z*.25f};
   float fr=70;float bx=gn(p.x*fr,p.z*fr+p.y*50,200)+.6f*gn(p.x*fr*2.3f,p.z*fr*2.3f+p.y*90,201),bz=gn(p.x*fr+9,p.z*fr+p.y*50,202);n.x+=bx*.16f;n.z+=bz*.16f;float l=1/sqrtf(n.x*n.x+n.y*n.y+n.z*n.z);n.x*=l;n.y*=l;n.z*=l;GN[r*W+c]=n;
   float ao=0;for(int k=0;k<12;k++){float t=k*.5236f,ct=cosf(t),st=sinf(t),mxs=0;for(float d=.02f;d<.7f;d*=1.7f){float s=(at(H,p.x+ct*d,p.z+st*d)-p.y)/d;if(s>mxs)mxs=s;}ao+=1-mxs/sqrtf(1+mxs*mxs);}GA[r*W+c]=ao/12;}
}
typedef struct{V gd;V sun;float sc[3],si,am[3],zen[3],hor[3],glow[3],gw,haze[3],hd,fog,stars,ex,disc;}L;
static void hsky(const L*l,V d,int c,int r,float*o){float y=cl((HY*HT-r)/(HY*HT)*1.0f,0,1);float t=1-expf(-powf(fmaxf(y-.12f,0),1.15f)*3.4f);for(int k=0;k<3;k++)o[k]=mx(l->hor[k],l->zen[k],t);float ca=d.x*l->gd.x+d.y*l->gd.y+d.z*l->gd.z;ca=acosf(cl(ca,-1,1));float g=.42f*expf(-ca/(.0095f*l->gw))+1.35f*expf(-ca*ca/(.00034f*l->gw));for(int k=0;k<3;k++)o[k]+=l->glow[k]*g;
 // thin high cloud, lit from the sun's side
 float X=d.x/(d.y+.10f),Y=1/(d.y+.10f);float q=fbm(X*.8f+3,Y*1.5f,7,300)+.45f*fbm(X*2.2f+Y*.8f,Y*3.4f,6,320);float cd=sm(.05f,.6f,q)*sm(.10f,.24f,y)*sm(.75f,.30f,y)*.55f;for(int k=0;k<3;k++)o[k]=mx(o[k],o[k]*1.15f+l->glow[k]*(.10f+1.1f*expf(-ca/.11f))+l->hor[k]*.2f,cd);
 if(l->stars>0){float s=rn(c/2,r/2,77);if(s>.99955f)for(int k=0;k<3;k++)o[k]+=l->stars*(s-.99955f)*2200*rn(c/2,r/2,78)*sm(.03f,.2f,d.y);}
 if(l->disc>0){float R=.0125f,q=ca/R;if(q<1.02f){float mx2=(d.x-l->gd.x)/R,my=(d.y-l->gd.y)/R,mz=sqrtf(fmaxf(0,1-mx2*mx2-my*my));float sea=sm(-.10f,.30f,fbm(mx2*1.25f+4,my*1.25f+2,5,700));float cr=fbm(mx2*5,my*5,4,720);float lit=cl(mx2*-.38f+my*.42f+mz*.86f,0,1);float b=l->disc*(.92f-.46f*sea+.16f*cr)*powf(lit,.75f)*sm(1.02f,.97f,q);for(int k=0;k<3;k++)o[k]=fmaxf(o[k]*(1-.35f*sm(1.02f,.98f,q)),b*(k==2?.86f:k==1?.95f:1)*sm(1.02f,.98f,q));}}
}
static void shade(const L*l,float*out){
#pragma omp parallel for schedule(dynamic,4)
 for(int r=0;r<HT;r++)for(int c=0;c<W;c++){float*o=out+3*(r*W+c);V d={(c+.5f-W*.5f)/F,-(r+.5f-HY*HT)/F,1};float dl=1/sqrtf(d.x*d.x+d.y*d.y+1);d.x*=dl;d.y*=dl;d.z*=dl;V p=GP[r*W+c];if(p.z>1e8f){hsky(l,d,c,r,o);continue;}
  V n=GN[r*W+c];float ao=GA[r*W+c];float nl=n.x*l->sun.x+n.y*l->sun.y+n.z*l->sun.z;float sh=1;if(nl>0){float pen=1;for(float t=.012f;t<5;t*=1.09f){float qy=p.y+.004f+l->sun.y*t;if(qy>1.75f)break;float g=(qy-at(H,p.x+l->sun.x*t,p.z+l->sun.z*t))/t*26;if(g<pen)pen=g;if(pen<=0)break;}sh=sm(0,1,cl(pen,0,1));}
  float steep=n.y;float nz=fbm(p.x*5,p.z*5+p.y*4,4,400),strat=gn(p.x*2,p.y*34+nz*2.2f,410);float al=p.y;
  V ns=nrm(p.x,p.z,.045f);float st2=ns.y*.8f+.2f*nrm(p.x,p.z,.016f).y;float snow=sm(.45f,.60f,st2+nz*.12f+.03f*strat)*sm(.10f,.62f,al+nz*.25f);snow=fmaxf(snow,.9f*sm(.27f,.42f,st2+nz*.16f)*sm(.8f,1.5f,al));
  float rock[3]={.135f+.03f*strat,.125f+.026f*strat,.13f+.022f*strat};float low=sm(.42f,.05f,al+nz*.1f)*sm(.45f,.8f,steep);rock[0]=mx(rock[0],.055f,low);rock[1]=mx(rock[1],.065f,low);rock[2]=mx(rock[2],.06f,low);
  float alb[3]={mx(rock[0],.80f,snow),mx(rock[1],.84f,snow),mx(rock[2],.90f,snow)};
  float dif=cl(nl,0,1)*sh,wrap=snow*.10f*cl(nl+.5f,0,1)*mx(.3f,1,sh);float bounce=cl(-n.z*.5f+.5f,0,1)*.25f;
  for(int k=0;k<3;k++)o[k]=alb[k]*(l->sc[k]*l->si*(dif+wrap)+l->am[k]*ao*(.55f+.45f*n.y+bounce));
  float D=p.z+.4f;float hz=1-expf(-l->hd*fmaxf(D,0)*expf(-fmaxf(p.y-.2f,0)*.62f));float fg=0; // valley mist lies low between the ranges
  float fn=.5f+.9f*fbm(p.x*.9f,p.z*1.4f,4,500);float top=l->fog*(.62f+.34f*fn)*(p.z>3.4f?1.5f:p.z>1.4f?1.05f:.75f);fg=sm(top,top*.05f,p.y)*cl(.50f+.55f*fn,0,.95f);float a=1-(1-hz)*(1-fg);float ca=d.x*l->gd.x+d.y*l->gd.y+d.z*l->gd.z;ca=acosf(cl(ca,-1,1));float gl=expf(-ca/.065f);
  for(int k=0;k<3;k++)o[k]=mx(o[k],l->haze[k]+l->glow[k]*gl*.55f,a);}
}
static V dir(float az,float el){az*=.0174533f;el*=.0174533f;V v={sinf(az)*cosf(el),sinf(el),cosf(az)*cosf(el)};return v;} // az: 0 behind the range, -90 left, 90 right, 180 behind you
static float tm(float x){x=fmaxf(0,x);return (x*(2.51f*x+.03f))/(x*(2.43f*x+.59f)+.14f);}
static void solo(){
#pragma omp parallel for
 for(int j=0;j<NZ;j++)for(int i=0;i<NX;i++){float x=X0+i*DX,z=Z0+j*DX,h=mass(x,z,5,2.8f,1.72f,1.35f,4242);
  for(int t=0;t<6;t++){float a=t*1.05f+rn(t,3,9),d=.34f+.30f*rn(t,4,9);h=smx(h,mass(x,z,5+cosf(a)*d*1.1f,2.8f-fabsf(sinf(a))*d*1.2f,1.72f*(.66f-.5f*(d-.3f)),.85f,900+t),.05f);}
  h*=1+.17f*(rdg(x*2.6f,z*2.6f,5,60)-.5f)*sm(.05f,.4f,h);h+=.04f*fbm(x*2.2f,z*2.2f,6,66)*sm(0,.4f,h)+.03f*rdg(x*6,z*6,5,71)*sm(.02f,.3f,h);H[j*NX+i]=fmaxf(0,h-.03f);}
 erode(500000,5);}
int main(int ac,char**av){if(ac>6&&!strcmp(av[6],"solo")){W=atoi(av[1]);HT=atoi(av[2]);HY=.985f;CY=0;F=W/atof(av[4])*(2.8f-CZ);H=malloc(4*NX*NZ);solo();GP=malloc(sizeof(V)*W*HT);GN=malloc(sizeof(V)*W*HT);GA=malloc(4*W*HT);gbuf();
  L v[3]={{dir(0,0),dir(-66,24),{.80f,.90f,1},3.6f,{.10f,.26f,.62f},{0},{0},{0},1,{.03f,.12f,.36f},.05f,0,0,1,0},{dir(0,0),dir(-66,20),{1,.60f,.24f},5.2f,{.20f,.17f,.28f},{0},{0},{0},1,{.10f,.07f,.10f},.03f,0,0,1,0},{dir(0,0),dir(-66,28),{1,.95f,.86f},3.9f,{.24f,.31f,.46f},{0},{0},{0},1,{.1f,.14f,.24f},.03f,0,0,1,0}};
  const char*nm[3]={"us","intl","bond"};float*o=malloc(12*W*HT);unsigned char*b=malloc(4*W*HT);for(int i=0;i<3;i++){shade(&v[i],o);for(int q=0;q<W*HT;q++){for(int k=0;k<3;k++)b[q*4+k]=(unsigned char)cl(powf(cl(tm(o[q*3+k]),0,1),1/2.2f)*255+.5f,0,255);V p=GP[q];float a=p.z>1e8f?0:sm(.012f,.10f,p.y);b[q*4+3]=(unsigned char)(a*255);if(p.z>1e8f)b[q*4]=b[q*4+1]=b[q*4+2]=60;}char fn[64];sprintf(fn,"peak-%s.rgba",nm[i]);FILE*f=fopen(fn,"wb");fwrite(b,1,4*W*HT,f);fclose(f);}return 0;}
W=atoi(av[1]);HT=atoi(av[2]);HY=atof(av[3]);float span=atof(av[4]);F=W/span*(RZ[0]-CZ);FILE*f=fopen("shares.txt","r");for(int i=0;i<11;i++)if(fscanf(f,"%f %f %f",&SH[0][i],&SH[1][i],&SH[2][i])!=3)return 1;fclose(f);
 H=malloc(4*NX*NZ);if(ac>5&&(f=fopen("h.bin","rb"))){if(!fread(H,4,NX*NZ,f))return 1;fclose(f);}else{terrain();erode(650000,3);fixpeaks();erode(150000,9);fixpeaks();f=fopen("h.bin","wb");fwrite(H,4,NX*NZ,f);fclose(f);}
 GP=malloc(sizeof(V)*W*HT);GN=malloc(sizeof(V)*W*HT);GA=malloc(4*W*HT);gbuf();
 f=fopen("peaks.txt","w");for(int r=0;r<3;r++)for(int k=0;k<=10;k++){float m=0,mx_=0,mz=0;for(float x=k-.22f;x<=k+.22f;x+=DX)for(float z=RZ[r]-.75f;z<=RZ[r]+.75f;z+=DX){float h=at(H,x,z);if(h>m){m=h;mx_=x;mz=z;}}float D=mz-CZ;fprintf(f,"%d %d %f %f %f\n",r,k,m/KP,.5f+(mx_-CX)/D*F/W,HY-(m-CY)/D*F/HT);}
 // the skyline of the back range, for the flag's walk
 for(int c=0;c<W;c+=W/240){int r=0;while(r<HT&&GP[r*W+c].z>1e8f)r++;fprintf(f,"S %f %f\n",(float)c/W,(float)r/HT);}fclose(f);
 L v[5]={
 {dir(-11,2.6f),dir(-64,11),{1,.60f,.34f},5.8f,{.085f,.17f,.40f},{.0020f,.0062f,.026f},{.090f,.118f,.245f},{.95f,.40f,.15f},6,{.060f,.105f,.235f},.16f,1.0f,0,1,0},
 {dir(-1,17),dir(-112,33),{1,.92f,.78f},3.1f,{.11f,.22f,.48f},{.0024f,.0100f,.044f},{.070f,.165f,.38f},{0,0,0},9,{.055f,.135f,.30f},.14f,.85f,0,.95f,0},
 {dir(8.5f,2.4f),dir(66,9),{1,.50f,.19f},6.6f,{.085f,.14f,.34f},{.0022f,.0055f,.024f},{.135f,.112f,.185f},{1.5f,.60f,.17f},7,{.105f,.095f,.18f},.17f,1.0f,0,1,0},
 {dir(13,1.2f),dir(76,4.5f),{1,.40f,.27f},1.9f,{.050f,.105f,.29f},{.0014f,.0042f,.0195f},{.052f,.070f,.175f},{.62f,.22f,.16f},7,{.030f,.057f,.15f},.18f,1.05f,.35f,1.12f,0},
 {dir(7.2f,8.3f),dir(118,40),{.60f,.76f,1},.50f,{.020f,.045f,.125f},{.0009f,.0026f,.0118f},{.0085f,.021f,.062f},{.016f,.028f,.060f},6,{.010f,.022f,.058f},.15f,.95f,1.6f,1.3f,1.1f}};
 const char*nm[5]={"dawn","day","gold","dusk","night"};float*o=malloc(12*W*HT);unsigned char*b=malloc(3*W*HT);
 for(int i=0;i<5;i++){if(ac>6&&!strstr(av[6],nm[i]))continue;shade(&v[i],o);for(long q=0;q<3l*W*HT;q++){float x=powf(cl(tm(o[q]*v[i].ex),0,1),1/2.2f);b[q]=(unsigned char)cl(x*255+(rn(q&4095,q>>12,5)-.5f)*1.6f+.5f,0,255);}char fn[64];sprintf(fn,"%s.ppm",nm[i]);f=fopen(fn,"wb");fprintf(f,"P6\n%d %d\n255\n",W,HT);fwrite(b,1,3*W*HT,f);fclose(f);printf("%s\n",nm[i]);}
}
