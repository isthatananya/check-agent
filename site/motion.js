(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const scene=$('cinema-scene'), range=$('rx-range'), compare=$('chapter-compare'), graph=$('sphere'), stage=graph.parentElement;
  const chapters=[...document.querySelectorAll('.cinema-chapters span')];
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const baseOverlay=window.checkAgentReplayOverlay;
  let replay, handle=0, shot=-1, running=false, start=0, activeStep=4, internal=false, energy=0, splitAt=0, wasSplit=false;
  let dimensions={edge:0,left:0,top:0,w:0,h:0};
  const effects=['read','warning','split','finish'];
  const cue=[
    ['01 / READ','The first three steps look ordinary.','The agent lists files and opens install.py.'],
    ['02 / REJECT','The edit is rejected.','A syntax error stops the edit. None of the ten other runs that reached this state solved the task.'],
    ['03 / COMPARE','Same file. Two paths.','After reading the file, 81% of the runs that got their edit through solved the task. None that took the rejected-edit branch did.'],
    ['04 / FINISH','Sixteen more steps.','The agent continues to step 20. The task remains unresolved.']
  ];
  const timings=[0,3400,6600,10000,14000];
  const burst = Array.from({length:32},(_,i)=>({
    angle:i*Math.PI*2/32+Math.sin(i*27.3)*.37, speed:48+(i*733%121), size:1.7+i%4*.52
  }));
  function size(){
    const a=graph.getBoundingClientRect(), b=stage.getBoundingClientRect();
    dimensions={edge:a.width,left:a.left-b.left,top:a.top-b.top,w:b.width,h:b.height};
  }
  const resize = new ResizeObserver(size);resize.observe(stage);resize.observe(graph);
  function setCue(i) {
    if(shot===i)return;
    shot=i; scene.dataset.shot=effects[i];
    const [slate,title,copy]=cue[i];
    $('cinema-slate').textContent=slate;
    $('cinema-title').textContent=title;
    $('cinema-copy').textContent=copy;
    $('cinema-narration').hidden=false;
    chapters.forEach((span,j)=>span.classList.toggle('is-active',i===j));
  }
  function move(n) {
    if(n===activeStep && Number(range.value)===n) return;
    if(n===replay.first_red_step) energy=performance.now();
    activeStep=n;
    internal=true;
    range.value=n;range.dispatchEvent(new Event('input',{bubbles:true}));
    internal=false;
  }
  function changeCompare(on) {
    if((compare.getAttribute('aria-pressed')==='true')!==on) {internal=true;compare.click();internal=false;}
  }
  function stop(complete=false) {
    if(!running)return;
    cancelAnimationFrame(handle);
    running=false;
    scene.dataset.shot=complete?'done':'idle';
    $('cinema-button-label').textContent=complete?'Watch again':'Watch the investigation';
    $('cinema-toggle').classList.remove('is-playing');
    if(!complete){$('cinema-narration').hidden=true;chapters.forEach(x=>x.classList.remove('is-active'));}
  }
  function frame(now) {
    if(!running)return;
    const t=now-start;
    document.querySelector('.cinema-bar').style.setProperty('--cinema-progress', Math.min(1,t/timings[4]));
    if(t>=timings[4]){stop(true);return;}
    const i=t>=timings[3]?3:t>=timings[2]?2:t>=timings[1]?1:0;
    setCue(i);
    if(i===0) move(t<1020?1:t<1960?2:3);
    if(i===1) move(replay.first_red_step);
    if(i===2) changeCompare(true);
    if(i===3) {
      const count=replay.steps.length-1;
      const step=reduced.matches?count:Math.min(count,replay.first_red_step+1+Math.floor((t-timings[3])/160));
      move(step);
    }
    handle=requestAnimationFrame(frame);
  }
  function begin(){
    if(!replay)return;
    if(running){stop();return;}
    $('rx-jump').click();  // end any manual playback and return to a consistent starting state
    running=true;shot=-1;activeStep=Number(range.value);
    start=performance.now();
    $('cinema-button-label').textContent='Stop investigation';
    $('cinema-toggle').classList.add('is-playing');
    handle=requestAnimationFrame(frame);
  }
  $('cinema-toggle').addEventListener('click',begin);
  $('cinema-enter').addEventListener('click',()=>{if(!running)begin()});
  range.addEventListener('input',()=>{
    if(running && !internal)stop();
    if(replay && Number(range.value)===replay.first_red_step)energy=performance.now();
  },true);
  document.querySelectorAll('[data-beat],#rx-jump,#rx-play,#hero-sample').forEach(el=>el.addEventListener('click',()=>stop(),true));
  compare.addEventListener('click',()=>{if(!internal)stop()},true);
  graph.addEventListener('pointerdown',()=>stop());
  document.addEventListener('keydown',e=>{if(e.key==='Escape')stop()});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
  window.addEventListener('check-agent-replay-data',({detail})=>{
    replay=detail.replay;activeStep=Number(range.value);size();
  },{once:true});
  const pin=$('cinema-pin'), win=$('cinema-win'), loss=$('cinema-loss');
  const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
  function label(el,p,txt,dy){
    const d=dimensions;
    if(!p||!d.edge){el.hidden=true;return}
    const sx=d.left+p[0]*d.edge/1500, sy=d.top+p[1]*d.edge/1500;
    el.hidden=false;
    if(el.textContent!==txt) el.textContent=txt;
    const maxX=d.w-(d.w<440?118:151);
    const lx=clamp(sx+12,4,maxX), ly=clamp(sy+dy,47,d.h-72);
    el.style.translate=lx.toFixed(1)+'px '+ly.toFixed(1)+'px';
  }
  window.checkAgentReplayOverlay=(ctx,pts,ix)=>{
    if(!replay || !pts.length){baseOverlay?.(ctx,pts,ix);return;}
    const i=Number(range.value), row=pts[ix.get(replay.path[i])];
    const split=compare.getAttribute('aria-pressed')==='true';
    if(split){
      if(!wasSplit)splitAt=performance.now();
      wasSplit=true;
      pin.hidden=true;
      const wt=replay.wrong_turn;
      const a=pts[ix.get(wt.wrong_turn_state)], good=pts[ix.get(wt.winners_next_state)], bad=pts[ix.get(wt.losers_next_state)];
      const t=reduced.matches?1:clamp((performance.now()-splitAt)/970,0,1);
      if(a){
        ctx.save();ctx.lineCap='round';
        const line=(b,color,delay)=>{
          if(!b)return;
          const k=clamp((t-delay)/(1-delay),0,1), f=1-(1-k)*(1-k);
          if(f===0)return;
          const px=a[0]+(b[0]-a[0])*f,py=a[1]+(b[1]-a[1])*f;
          ctx.strokeStyle=color;ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(a[0],a[1]);ctx.lineTo(px,py);ctx.stroke();
          ctx.shadowColor=color;ctx.shadowBlur=17;ctx.fillStyle=color;
          ctx.beginPath();ctx.arc(px,py,9,0,Math.PI*2);ctx.fill();ctx.shadowBlur=0;
        };
        line(bad,'#d69af2',0);line(good,'#b1b3ea',.24);
        ctx.fillStyle='#eaeaf7';ctx.beginPath();ctx.arc(a[0],a[1],7,0,Math.PI*2);ctx.fill();ctx.restore();
      }
      if(t>.68) label(win,good,Math.round(wt.winners_rate*100)+'% solved',-47); else win.hidden=true;
      if(t>.48) label(loss,bad,Math.round(wt.losers_rate*100)+'% solved',20); else loss.hidden=true;
    }else{
      wasSplit=false;
      baseOverlay?.(ctx,pts,ix);
      win.hidden=loss.hidden=true;
      const hit=i===replay.first_red_step;
      if(hit || running && i<5) label(pin,row,hit?'04 · Rejected':i===3?'03 · Read file':String(i).padStart(2,'0')+' · List files',-31);
      else pin.hidden=true;
      if(hit && row && energy && !reduced.matches){
        const p=(performance.now()-energy)/800;
        if(p>=0&&p<1) {
          ctx.save();ctx.strokeStyle='rgba(214,154,242,'+((1-p)*(1-p)).toFixed(3)+')';
          for(const b of burst){
            const v=b.speed*(1-(1-p)*(1-p)), vx=Math.cos(b.angle), vy=Math.sin(b.angle);
            ctx.lineWidth=b.size*(1-p*.75);ctx.beginPath();
            ctx.moveTo(row[0]+vx*(v+11),row[1]+vy*(v+11));
            ctx.lineTo(row[0]+vx*(v+11+14*(1-p)),row[1]+vy*(v+11+14*(1-p)));
            ctx.stroke();
          }
          ctx.restore();
        }
      }
    }
  };
  const prologue=document.querySelector('.story-prologue');
  if(!reduced.matches){
    const plot=prologue?.querySelector('svg .teaser-live');
    if(plot?.animate) plot.animate([{strokeDashoffset:1},{strokeDashoffset:0}],{duration:1800,delay:150,easing:'cubic-bezier(.25,.75,.3,1)'});
    const checker=$('tool');
    const nebula=new IntersectionObserver(rows=>rows.forEach(x=>checker.classList.toggle('cinema-galaxy',x.isIntersecting)),{rootMargin:'130px'});
    nebula.observe(checker);
  }
})();
