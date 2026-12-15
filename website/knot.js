// A torus knot seen as a family of strands. Paint once at each viewport size.
(() => {
  const canvas = document.querySelector('#knot');
  const ctx = canvas.getContext('2d');
  const {PI, sin, cos} = Math;
  const tau = PI * 2;
  function paint() {
    let seed = 721;
    const rand = () => ((seed = Math.imul(seed, 16807) >>> 0) / 4294967296);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = canvas.clientWidth, h = canvas.clientHeight;
    canvas.width = w*dpr;
    canvas.height = h*dpr;
    ctx.scale(dpr,dpr);
    ctx.translate(w/2,h/2);
    const unit = Math.min(w / 9.55, h / 7.9);
    const star = (x,y,r,a) => {
      const fade = ctx.createRadialGradient(x,y,0,x,y,r*6);
      fade.addColorStop(0, 'rgba(255,195,94,' + a + ')');
      fade.addColorStop(1,'rgba(255,144,33,0)');
      ctx.fillStyle = fade;
      ctx.fillRect(x-r*6,y-r*6,12*r,12*r);
      ctx.beginPath();
      ctx.arc(x,y,r,0,tau);
      ctx.fillStyle = 'rgba(255,237,185,'+Math.min(1,1.8*a)+')';
      ctx.fill();
    };
    const point = (t,a,r) => {
      const phase = a + 4*t + .55*sin(3*t);
      const s = r*(.43+.13*cos(3*t+.7));
      const d = 2.07 + 1.02*cos(3*t) + s*cos(phase);
      const x = d*cos(2*t), y = d*sin(2*t), z = 1.16*sin(3*t)+s*sin(phase);
      return [(x*.97+y*.34+.26*z)*unit*1.11, (y*.9-x*.31-.58*z)*unit*.91, z];
    };
    ctx.globalCompositeOperation='lighter';
    for(let i=0;i<860;i++) {
      const x=(rand()-.5)*w, y=(rand()-.5)*h;
      star(x,y,.2+rand()**6*1.4,.03+rand()**4*.48);
    }
    // Thin orbital lines outside the main bundle.
    for(let j=0;j<23;j++) {
      ctx.beginPath();
      for(let i=0;i<=500;i++){
        const [x,y]=point(tau*i/500,j*.28,1.45+.085*j);
        ctx.lineTo(x,y);
      }
      ctx.strokeStyle='rgba(235,165,76,.15)';
      ctx.lineWidth=.56;
      ctx.stroke();
    }
    const segments=[];
    for(let j=0;j<144;j++){
      const a = j/144*tau, r = j%7===0 ? .35+rand()*1.5 : .98+.045*sin(j*4);
      const alpha = .18+.50*rand()**3;
      let prev=point(0,a,r);
      for(let i=1;i<=520;i++) {
        const t=tau*i/520, p=point(t,a,r);
        const lum = .54+.31*cos(3*t+a*.4)+.15*sin(8*t+a);
        const light = (p[2]+2)/4;
        segments.push([prev,p,alpha*(.27+.73*lum)*(.2+.94*light),j]);
        prev=p;
      }
    }
    // Depth ordering keeps the overpasses distinct.
    segments.sort((a,b)=>a[1][2]-b[1][2]);
    let depth=-1.6;
    for(const [p,q,a,j] of segments){
      if(q[2]>depth){
        depth+=.04;
        ctx.globalCompositeOperation='source-over';
        ctx.fillStyle='rgba(10,12,14,.16)';
        for(let i=0;i<400;i++){
          const [x,y,z]=point(i*tau/400,0,0);
          if(Math.abs(z-depth)<.045){
            ctx.beginPath();ctx.arc(x,y,unit*.32,0,tau);ctx.fill();
          }
        }
        ctx.globalCompositeOperation='lighter';
      }
      ctx.beginPath();ctx.moveTo(p[0],p[1]);ctx.lineTo(q[0],q[1]);
      ctx.lineWidth=j%17===0?1.25:.68;
      ctx.strokeStyle='rgba(255,172,70,'+a+')';
      ctx.stroke();
      if(rand()<.019) star(q[0],q[1],rand()**3*1.48+.3,Math.min(.85,a*2.4));
    }
    for(let i=0;i<1600;i++){
      const [x,y]=point(rand()*tau,rand()*tau,1+rand()**2*2.1);
      star(x,y,.25+rand()**6*1.75,.06+rand()**3*.46);
    }
  }
  let timer;
  paint();
  window.addEventListener('resize',()=>{clearTimeout(timer);timer=setTimeout(paint,140)});
})();
