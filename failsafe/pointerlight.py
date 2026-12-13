"""The pointer light, lifted from erasure.

Same shape, size, colours, blend mode, hover state, easing and offset as the
cursor on erasure's pages. It is a light that follows the pointer; the native
cursor is never hidden, so text fields and selections behave as usual.
"""

CSS = """
#glow{position:fixed;left:0;top:0;width:26px;height:26px;border-radius:50%;pointer-events:none;z-index:9998;
  transform:translate3d(-100px,-100px,0);mix-blend-mode:screen;opacity:0;transition:opacity .4s ease;
  background:radial-gradient(circle,rgba(88,231,255,.85) 0%,rgba(88,231,255,.28) 38%,rgba(88,231,255,0) 70%);
  filter:blur(1px)}
#glow.on{opacity:.95}
#glow:after{content:"";position:absolute;left:50%;top:50%;width:4px;height:4px;margin:-2px 0 0 -2px;border-radius:50%;background:#EAFBFF;box-shadow:0 0 10px rgba(88,231,255,.95)}
#glow.hot{width:44px;height:44px;filter:blur(2px)}
#glow.hot:after{width:3px;height:3px}
@media (hover:none),(pointer:coarse){#glow{display:none}}
@media (prefers-reduced-motion: reduce){#glow{display:none}}
"""

JS = """
(function(){
  var g=document.getElementById('glow'); if(!g) return;
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  if(window.matchMedia('(pointer: coarse)').matches) return;
  var tx=innerWidth/2, ty=innerHeight/2, x=tx, y=ty, seen=false, raf=null;
  addEventListener('mousemove',function(e){
    tx=e.clientX; ty=e.clientY;
    if(!seen){ seen=true; x=tx; y=ty; g.classList.add('on'); }
    if(!raf) raf=requestAnimationFrame(tick);
  },{passive:true});
  addEventListener('mouseleave',function(){ g.classList.remove('on'); });
  function tick(){
    raf=null;
    x+=(tx-x)*.22; y+=(ty-y)*.22;
    g.style.transform='translate3d('+(x-13)+'px,'+(y-13)+'px,0)';
    if(Math.abs(tx-x)>.4||Math.abs(ty-y)>.4) raf=requestAnimationFrame(tick);
  }
  var HOT='a,button,.step,.syspanel,.term,.proof>div,.harness .hstep,input,.run,.pill,.card,canvas';
  document.addEventListener('mouseover',function(e){
    if(e.target.closest&&e.target.closest(HOT)) g.classList.add('hot');
  });
  document.addEventListener('mouseout',function(e){
    if(e.target.closest&&e.target.closest(HOT)) g.classList.remove('hot');
  });
})();
"""

BLOCK = '<div id="glow" aria-hidden="true"></div><style>' + CSS + '</style><script>' + JS + '</script>'
DRIVER = '<style>' + CSS + '</style><script>' + JS + '</script>'


def inject(html):
    """Add the pointer light to a page, once.

    The landing page already carries an empty #glow div from its own markup, so
    there the driver goes in on its own; everywhere else the div comes with it.
    """
    if not html or 'x+=(tx-x)*.22' in html:
        return html
    low = html.lower()
    block = DRIVER if 'id="glow"' in low else BLOCK
    cut = low.rfind("</body>")
    if cut < 0:
        return html + block
    return html[:cut] + block + html[cut:]
