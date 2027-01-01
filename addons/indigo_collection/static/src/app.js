(() => {
'use strict'
const $ = s => document.querySelector(s)
const paths = {
  search:'<circle cx="10.5" cy="10.5" r="7.6"/><path d="m16 16 5 5"/>',
  heart:'<path d="M12 21 3.7 12.4C-2.1 5.9 6.3-.3 12 5.9 17.7-.3 26.1 5.9 20.3 12.4Z"/>',
  up:'<path d="M5 19 19 5M6 5h13v13"/>',down:'<path d="m6 9 6 6 6-6"/>',
  right:'<path d="M3 12h18m-7-7 7 7-7 7"/>',left:'<path d="M21 12H3m7-7-7 7 7 7"/>',
  single:'<path d="M6 22V2h12v20ZM9 12v1"/>',double:'<path d="M2 22V2h20v20ZM12 2v20m-3-10v1m6-1v1"/>',
  expand:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/>',
  menu:'<path d="M2 6h20M2 12h20M2 18h14"/>',close:'<path d="M5 5l14 14M5 19 19 5"/>',
  grid:'<path fill="currentColor" stroke="none" d="M1 1h6v6H1zm8 0h6v6H9zm8 0h6v6h-6zM1 9h6v6H1zm8 0h6v6H9zm8 0h6v6h-6zM1 17h6v6H1zm8 0h6v6H9zm8 0h6v6h-6z"/>',
  large:'<path fill="currentColor" stroke="none" d="M1 1h9.5v9.5H1zm12.5 0H23v9.5h-9.5zM1 13.5h9.5V23H1zm12.5 0H23V23h-9.5z"/>'
}
function icon(key){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+paths[key]+'</svg>'}
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon))
const {title,names,prepare,matchDesigns,previewSet}=window.IndigoDesigns
const slides=['dd-01','dd-04','sd-04']
const pad=n=>String(n).padStart(2,'0')
const doors=new Map()
const catalog=prepare(JSON.parse($('main').dataset.catalog))
const dealer=document.body.classList.contains('trade')
catalog.forEach(d=>doors.set(d.code,d))
let mode='all',limit=12,slide=0,view='',current,notice,found=[]
let saved={}, inlineDoor=null, inlineZoom=false
const initial=doors.get($('main').dataset.detail)
try{saved=JSON.parse(localStorage.getItem('id-favorites-v1')||'{}')}catch{}
const modal=$('#panel'), content=$('#content'), query=$('#query'), finish=$('#finish'), styleFilter=$('#style')
const params=new URLSearchParams(location.search)
if(!initial&&['SD','DD'].includes(params.get('type'))) mode=params.get('type')
if(!initial)styleFilter.value=Array.from(styleFilter.options).find(o=>o.value===params.get('style'))?.value||''
if(catalog.some(d=>d.sources.bronze_eco)) finish.add(new Option('Bronze ECO','bronze_eco'))
for(const opt of Array.from(finish.options)){
 const c=opt.value.toLowerCase()
 if(c&&!catalog.some(d=>d.sources[c]))opt.remove()
 else if(!initial&&params.get('color')===c)opt.selected=true
}
saved=Object.fromEntries([...doors.keys()].filter(k=>Object.hasOwn(doors.get(k).sources,saved?.[k])).map(k=>[k,saved[k]]))
let searchedColor=''
function filteredColor(d){return finish.value.toLowerCase()||searchedColor||d.color}
function paint(d){return d.preview||filteredColor(d)}
function configure(d,color){
 const url=new URL(d.url,location.origin)
 url.searchParams.set('type',d.type)
 if(color!=='original')url.searchParams.set('color',color)
 location.assign(url)
}
function fit(img){
 const frame=img.parentElement
 const ratio=img.naturalWidth/img.naturalHeight
 if(Math.abs(ratio-1)<0.01&&img.naturalWidth===1024&&img.src.includes('/door_image/'))return
 frame.style.setProperty('--height','100%')
 frame.style.setProperty('--ratio',ratio)
 if(ratio>1.1||ratio<.38||(!frame.classList.contains('double')&&ratio>.62))frame.classList.add('uncropped')
}
document.addEventListener('load',e=>{if(e.target.matches?.('.door img'))fit(e.target)},true)
function product(d,color=paint(d),lazy=false,thumbnail=false){
 const double=d.type==='DD'
 const ratio=double?842/886:419/897
 const height=double?115.35:114.2
 const candidates=thumbnail&&d.previews?.includes(color)&&previewSet(d.sources[color])
 const responsive=candidates?`srcset="${candidates}" sizes="(max-width:760px) 43vw, 25vw"`:''
 return `<span class="door ${double?'double':''}" style="--ratio:${ratio};--height:${height}%"><img ${lazy?'loading="lazy"':''} ${responsive} src="${d.sources[color]}" alt="${d.code} · ${names[d.type]} · ${title(color)}"></span>`
}
function chips(d,color){
 return '<div class="chips">'+Object.keys(d.sources).filter(c=>c!=="original").map(c=>`<button class="chip ${c}" title="${title(c)}" aria-label="${d.code} ${c}" aria-pressed="${color===c}" data-paint="${c}" data-code="${d.code}"></button>`).join('')+'</div>'
}
function heart(d){
 return `<button class="save" data-save="${d.code}" aria-label="Save ${d.code}" aria-pressed="${!!saved[d.code]}">${icon('heart')}</button>`
}
function card(d,fromSaved=false,lazy=false){
 const color=fromSaved?saved[d.code]:paint(d)
 return `<article><button class="stage cardpic" data-open="${d.code}">${product(d,color,lazy,true)}</button>${heart(d)}
 <div class="meta"><button data-open="${d.code}">${d.code}</button>${chips(d,color)}</div>
 <div class="sub">${names[d.type]} · ${title(color)}</div>
 ${dealer?`<button class="trade-price" data-open="${d.code}"><strong>${d.price?'$'+d.price.toLocaleString('en-US'):'On request'}</strong> Configure ↗</button>`:''}</article>`
}
function render(){
 const word=query.value.trim()
 const {matches,color}=matchDesigns(catalog,word,finish.value.toLowerCase())
 searchedColor=color
 $('#find button').hidden=!query.value
 const ids=new Set()
 found=[...doors.values()].filter(d=>{
  if(mode!=='all'&&mode!==d.type||styleFilter.value&&styleFilter.value!==d.style||!matches(d)||ids.has(d.family)||!d.sources[filteredColor(d)])return false
  ids.add(d.family);return true
 })
 document.querySelectorAll('[data-type]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.type===mode))
 $('#finishLabel').textContent=finish.value||'All finishes';$('#styleLabel').textContent=styleFilter.value||'All styles'
 $('#summary').hidden=!(mode!=='all'||word||finish.value||styleFilter.value)
 $('#summary span').textContent=found.length+(found.length===1?' design':' designs')
 $('#products').innerHTML=found.slice(0,limit).map((d,i)=>card(d,false,!!initial||i>=4)).join('')||'<p class="empty">No designs found. Try a different code or clear the filters.</p>'
 $('#more').innerHTML=found.length?`<p>Showing ${Math.min(limit,found.length)} of ${found.length} designs</p>`+(limit<found.length?'<button data-do="more" class="outline">Show more '+icon('down')+'</button>':'<button data-do="top" class="outline">Back to collection ↑</button>'):''
}
function filter(){
 limit=12
 doors.forEach(d=>delete d.preview)
 if(!initial){
  const url=new URL(location.href)
  url.searchParams.delete('show')
  for(const [key,value] of Object.entries({search:query.value.trim(),type:mode==='all'?'':mode,color:finish.value.toLowerCase(),style:styleFilter.value})){
   if(value)url.searchParams.set(key,value)
   else url.searchParams.delete(key)
  }
  history.replaceState(null,'',url)
 }
 render()
}
query.oninput=finish.onchange=styleFilter.onchange=filter
query.onkeydown=e=>{
 if(e.key==='Escape')act('clear')
 if(e.key==='Enter'&&!e.isComposing){
  e.preventDefault()
  if(found.length===1)$('#products [data-open]').click()
  else if(found.length)$('#products').scrollIntoView()
 }
}
function toggleSaved(code,color){
 if(saved[code])delete saved[code];else saved[code]=color
 updateSaved()
}
function updateSaved(){
 try{localStorage.setItem('id-favorites-v1',JSON.stringify(saved))}catch{}
 const total=Object.keys(saved).length
 $('#count').hidden=!total;$('#count').textContent=total
 $('[data-tool=saved]').classList.toggle('active',!!total)
 document.querySelectorAll('[data-save]').forEach(b=>b.setAttribute('aria-pressed',!!saved[b.dataset.save]))
}
function show(page,html,narrow=false){
 view=page;modal.className=narrow?'narrow':'';content.innerHTML=html
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
}
modal.onclose=()=>{view=''}
modal.addEventListener('click',e=>{if(e.target===modal&&e.clientX>=0){const r=modal.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closePanel()}})
function detail(d,color,inline=false){
 if(!d.sources[color])color=d.color
 current={...d,color}
 const types=[...doors.values()].filter(x=>x.family===d.family).sort((a,b)=>b.type.localeCompare(a.type))
 const html=`<div class="detail"><div class="stage">${product(d,color)}<button class="zoom" data-do="zoom" aria-label="Enlarge photo">${icon('expand')}</button></div>
 <div class="pad"><div class="kicker">${d.style} series</div>
 <div class="row">${inline?`<h1>${d.code}</h1>`:`<h2>${d.code}</h2>`}${heart(d)}</div>
 <p>Decorative metalwork over frosted glass.</p>
 <h3>Door type</h3><div class="pair">${types.map(x=>`<button data-variant="${x.code}" aria-pressed="${d.type===x.type}">${icon(x.type==='SD'?'single':'double')}${names[x.type]}</button>`).join('')}</div>
 <h3>Finish &nbsp;·&nbsp; ${title(color)}</h3>${chips(d,color)}
 <button data-do="quote" class="primary">Request a quote ${icon('up')}</button>
 ${inline?'':'<a class="textlink" href="'+d.url+'?type='+d.type+'&amp;color='+color+'">Open product page ↗</a>'}
 </div></div>`
 if(inline){
  inlineDoor=current
  $('#design').hidden=false
  $('.banner').hidden=true
  $('#design').innerHTML='<a href="/shop" class="textlink">← Door Collection</a>'+html
  if(!document.title.startsWith(d.code+' '))document.title=d.code+' '+title(names[d.type])+' Design | Indigo Decors'
  const url=new URL(location.href)
  url.searchParams.set('type',d.type)
  url.searchParams.set('color',color)
  history.replaceState(null,'',url)
 }else show('detail',html)
}
function favorites(){
 const cards=Object.keys(saved).filter(k=>doors.has(k))
 show('saved',`<div class="pad"><div class="kicker">Your selection</div><h2>Saved <em>designs</em></h2>
 ${cards.length?'<div class="saved">'+cards.map(k=>card(doors.get(k),true)).join('')+'</div>'+(dealer?'':'<br><button class="primary" data-do="quote">Request a quote ↗</button>'):'<p>Select the heart on a door to save it here.</p><button class="outline" data-do="top">Browse collection</button>'}</div>`)
}
function quote(inline=false){
 const list=inline||view==='detail'?[current.code+' · '+title(current.color)]:Object.keys(saved).map(k=>k+' · '+title(saved[k]))
 show('quote',`<form class="pad quote-form" action="/indigo/quote" method="post">
 <div class="kicker">Indigo Decors</div><h2>Request a <em>quote</em></h2>
 <p>Send your project details to our Miami team. We’ll reply by email.</p>
 <div class="quote-fields">
 <label>Your name *<input name="name" required maxlength="120" autocomplete="name"></label>
 <label>Email *<input name="email" type="email" required maxlength="254" autocomplete="email"></label>
 <label>Phone<input name="phone" type="tel" maxlength="40" autocomplete="tel"></label>
 <label>Installation city<input name="city" maxlength="120" placeholder="Miami, FL"></label>
 </div>
 <input name="website_url" hidden tabindex="-1" autocomplete="off">
 <label>Designs and finishes *<textarea id="selection" name="selection" required maxlength="6000" rows="2" placeholder="Door code, type and finish"></textarea></label>
 <label>Notes<textarea name="notes" rows="2" maxlength="3000" placeholder="Size, quantity or other project details"></textarea></label>
 <p role="alert" hidden></p>
 <button type="submit" class="primary">Send request ${icon('right')}</button>
 <small>To sales@indigodecors.com</small></form>`,true)
 $('#selection').value=list.join('\n')
 const form=content.querySelector('form')
 const send=form.querySelector('[type=submit]')
 const status=form.querySelector('[role=alert]')
 const close=modal.querySelector('.close')
 const original=send.innerHTML
 form.onsubmit=async e=>{
  e.preventDefault()
  if(send.disabled)return
  const data=new FormData(form)
  data.set('csrf_token',$('meta[name="indigo-quote-csrf"]').content)
  status.hidden=true
  send.disabled=close.disabled=true
  send.textContent='Sending…'
  form.inert=true
  try{
   const response=await fetch(form.action,{method:'POST',body:data,signal:AbortSignal.timeout(35000)})
   if(response.status===400)throw new Error('fields')
   if(response.status===429)throw new Error('recent')
   if(!response.ok||!(await response.json()).sent)throw new Error('delivery')
   show('sent',`<div class="pad"><div class="kicker">Indigo Decors</div><h2>Request <em>sent.</em></h2>
   <p>Thank you. Our sales team will reply to the email address you provided.</p>
   <button class="primary" data-do="close">Done</button></div>`,true)
   content.querySelector('button').focus()
  }catch(error){
   status.textContent=error.message==='fields'?'Check your name, email and design details. If this page has expired, refresh it.':
    error.message==='recent'?'A request was just sent. Wait 30 seconds before sending another.':
    'We couldn’t confirm delivery. Your details are still here. You can email sales@indigodecors.com directly.'
   status.hidden=false
   form.inert=false
   status.scrollIntoView({block:'nearest'})
  }finally{
   send.disabled=close.disabled=false
   send.innerHTML=original
  }
 }
}
function scene(i){
 show('scene',`<img class="photo" src="/indigo_theme/static/src/img/gallery/${slides[i]}.jpg" alt="Indigo Decors installation">`)
}
function closePanel(){
 if(content.querySelector('.quote-form[inert]'))return
 if(view==='zoom'&&!inlineZoom)detail(current,current.color)
 else modal.close()
}
modal.oncancel=e=>{e.preventDefault();closePanel()}
function act(action){
 switch(action){
 case 'close':closePanel();break
 case 'prev':case 'next':
  slide=(slide+(action==='prev'?2:1))%3
  $('#scene').style.backgroundImage='url(/indigo_theme/static/src/img/gallery/'+slides[slide]+'.jpg)'
  $('#slideNum').textContent=pad(slide+1);$('#progress').style.width=(slide+1)*100/3+'%';break
 case 'enlarge':scene(slide);break
 case 'saved':favorites();break
 case 'quote':if(!dealer)quote();break
 case 'top':modal.close();$('#collection').scrollIntoView();break
 case 'reset':mode='all';finish.value=styleFilter.value=''
 case 'clear':query.value='';filter();query.focus();break
 case 'large':case 'grid':
  $('#products').classList.toggle('large',action==='large')
  document.querySelectorAll('.layout button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.do===action));break
 case 'more':limit+=12;render();break
 case 'zoom':show('zoom','<div class="big"><button data-do="magnify" aria-label="Toggle magnification">'+product(current,current.color)+'</button></div>');break
 case 'magnify':$('.big').classList.toggle('full');break
 }
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return
 const a=b.dataset
 const inline=!!b.closest('#design')
 if(inline)current=inlineDoor
 if(a.do==='zoom')inlineZoom=inline
 if(a.do==='quote'&&inline)quote(true)
 else if(a.do)act(a.do)
 if(a.type){mode=a.type;filter()}
 if(a.open){const d=doors.get(a.open);(dealer?configure:detail)(d,view==='saved'?saved[a.open]:paint(d))}
 if(a.variant)detail(doors.get(a.variant),current.color,inline)
 if(a.save){
  toggleSaved(a.save,inline||view==='detail'?current.color:paint(doors.get(a.save)))
  if(view==='saved')favorites()
  else if(!modal.open){clearTimeout(notice);$('#toast').textContent=saved[a.save]?'Design saved':'Removed from saved designs';notice=setTimeout(()=>$('#toast').textContent='',1550)}
 }
 if(a.paint){
  const d=doors.get(a.code)
  if(inline||view==='detail'){detail(d,a.paint,inline);if(saved[d.code]){saved[d.code]=a.paint;updateSaved()}}
  else if(view==='saved'){saved[d.code]=a.paint;updateSaved();favorites()}
  else {
   d.preview=a.paint
   if(saved[d.code]){saved[d.code]=a.paint;updateSaved()}
   b.closest('article').outerHTML=card(d)
  }
 }
})
render();updateSaved()
document.querySelectorAll('[data-tool]:not([data-tool="search"])').forEach(link=>link.addEventListener('click',e=>{
 if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return
 e.preventDefault()
 act(link.dataset.tool)
}))
if(['saved','quote'].includes(params.get('show')))act(params.get('show'))
if(initial)detail(initial,params.get('color'),true)
else if(mode!=='all'||query.value||finish.value)$('#collection').scrollIntoView()

})()
