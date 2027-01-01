(() => {
'use strict'
// One vocabulary and ranking for the quick finder and the full collection.
const title=s=>s==='bronze_eco'?'Bronze ECO':s==='original'?'Original':s[0].toUpperCase()+s.slice(1)
const names={SD:'Single door',DD:'Double door',sidelite:'Door with sidelites',custom:'Custom design'}
const preferred=[36,1,38,18,86,85,29,3,51,6,4,32,2,14,17,7]
function styleOf(n){
  if([2,8,14,15,19,37,39,40,41,42,85,86].includes(n))return 'Organic'
  if([3,4,5,29,30,31,33,34,54,55,57,58,59,60,61,62,63].includes(n))return 'Classic'
  if([9,20,21,22,23,25,26,48,49,50,64,65,66,93].includes(n))return 'Minimal'
  return 'Geometric'
}
function prepare(catalog){
 const rank=n=>preferred.includes(n)?preferred.indexOf(n):preferred.length
 for(const item of catalog){
  item.n=Number(item.family.replace(/^ID/, ''))
  item.style=styleOf(item.n)
 }
 catalog.sort((a,b)=>rank(a.n)-rank(b.n))
 const order=[...new Set(catalog.map(d=>d.family))]
 catalog.sort((a,b)=>{
  const i=order.indexOf(a.family), j=order.indexOf(b.family)
  const featuredType = {ID85:'SD',ID86:'DD'}[a.family] || (i%2?'DD':'SD')
  return i-j || Number(b.type===featuredType)-Number(a.type===featuredType)
 })
 return catalog
}
const aliases={single:'sd',singles:'sd',sencillas:'sd',dobles:'dd',sencilla:'sd',sencillo:'sd',simple:'sd',double:'dd',doble:'dd',
 blancas:'white',negras:'black',blanco:'white',blanca:'white',negro:'black',negra:'black',bronce:'bronze',
 organico:'organic',organica:'organic',clasico:'classic',clasica:'classic',
 geometrica:'geometric',geometrico:'geometric',minimalista:'minimal'}
const vocabulary={...aliases,white:'white',black:'black',bronze:'bronze',bronzeeco:'bronzeeco'}
function keyword(word){
 if(Object.hasOwn(vocabulary,word))return vocabulary[word]
 if(word.length<2)return word
 const completions=new Set(Object.keys(vocabulary).filter(key=>key.startsWith(word)).map(key=>vocabulary[key]))
 if(completions.size===1)return [...completions][0]
 if(completions.has('bronze')&&completions.has('bronzeeco'))return 'bronze'
 return word
}
function searchTerms(value){
 const words=value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
  .replace(/\bid\s*[-#]?\s*(?=\d)/g,'').replace(/\b(?:bronze|bronce)[ _-]+eco\b/g,'bronzeeco')
  .match(/[a-z]+|\d+/g)||[]
 return words.filter(w=>!['door','doors','puerta','puertas','de','color','design','diseño','diseno','modelo'].includes(w))
  .map(keyword)
}

function matchDesigns(catalog,word,finish=''){
 const terms=searchTerms(word)
 const number=terms.find(w=>/^\d+$/.test(w))
 const exact=number && catalog.some(d=>d.n===Number(number))
 const colors=terms.filter(w=>['black','white','bronze','bronzeeco'].includes(w))
 const color=colors[0]==='bronzeeco'?'bronze_eco':colors[0]||''
 const matches=d=>terms.every(w=>{
  if(/^\d+$/.test(w))return exact?d.n===Number(w):d.family.slice(2).startsWith(w)
  if(colors.includes(w))return (finish||color).replace('_','')===w && !!d.sources[finish||color]
  return [d.type,names[d.type],d.style,d.family].some(k=>k?.toLowerCase().startsWith(w))
 })
 return {matches,color}
}

const dialog=document.querySelector('.ic-finder')
// The design endpoint contains the version hash. Keep it on every preview.
function previewSet(url){
 return url.startsWith('/indigo/door_image/') ?
  url+'&preview=card 384w, '+url+'&preview=home 640w, '+url+'&preview=large 960w' : ''
}
window.IndigoDesigns={prepare,matchDesigns,title,names,openFinder,previewSet}
if(!dialog)return
const field=dialog.querySelector('input')
const results=dialog.querySelector('.if-results')
const status=dialog.querySelector('.if-status')
const browse=dialog.querySelector('.if-all')
const triggers=document.querySelectorAll('[data-tool="search"]')
let rows,loading,submitPending=false

function load(){
 if(loading)return loading
 const embedded=document.querySelector('main[data-catalog]')
 loading=(embedded ? Promise.resolve(JSON.parse(embedded.dataset.catalog)) :
  fetch('/indigo/collection/search',{headers:{Accept:'application/json'}}).then(r=>{
   if(!r.ok)throw Error('Catalog unavailable')
   return r.json()
  })).then(data=>{
   rows=prepare(data)
   if(dialog.open){
    render()
    if(submitPending)choose()
   }
  }).catch(()=>{
   loading=null
   status.textContent='Could not load designs. Search in the collection below.'
   browse.textContent='Search collection →'
  })
 return loading
}
function entry(d,finish){
 const color=finish||d.color
 const url=new URL(d.url,location.origin)
 url.searchParams.set('type',d.type)
 if(color!=='original')url.searchParams.set('color',color)
 const a=document.createElement('a')
 a.href=url
 const img=new Image()
 const src=d.sources[color]
 img.src=d.previews?.includes(color)?src+'&preview=finder':src
 img.alt=''
 img.addEventListener('error',()=>{img.style.visibility='hidden'})
 const label=document.createElement('span')
 const code=document.createElement('strong')
 code.textContent=d.code
 label.append(code,(names[d.type]||d.type)+' · '+title(color))
 a.append(img,label,'↗')
 return a
}
function render(){
 const text=field.value.trim()
 browse.href=text?'/shop?search='+encodeURIComponent(text):'/shop'
 browse.textContent=text?'View in collection →':'Browse collection →'
 if(!rows){
  status.textContent='Loading designs…'
  load()
  return
 }
 const {matches,color}=matchDesigns(rows,text)
 const found=rows.filter(matches)
 const visible=text?found.slice(0,6):found.filter((d,i)=>found.findIndex(x=>x.family===d.family)===i).slice(0,3)
 status.textContent=!found.length?'No matches. Try a number or a different finish.':
  !text?'Featured designs':found.length===1?'1 match · Enter to open':
  (found.length>6?'First 6 of ':'')+found.length+' matches'
 results.replaceChildren(...visible.map(d=>entry(d,color)))
 results.scrollTop=0
}
// On mobile the software keyboard can cover part of the layout viewport.
function fitFinder(){
 const viewport=window.visualViewport
 if(!viewport)return
 dialog.style.setProperty('--if-height',viewport.height+'px')
 dialog.classList.toggle('if-compact',viewport.height<500)
}
dialog.addEventListener('close',()=>window.visualViewport?.removeEventListener('resize',fitFinder))
function openFinder(value=''){
 field.value=value
 submitPending=false
 fitFinder()
 window.visualViewport?.addEventListener('resize',fitFinder)
 dialog.showModal()
 field.focus({preventScroll:true})
 field.select()
 render()
}
function choose(){
 if(!rows){submitPending=true;return}
 if(results.childElementCount===1)results.firstElementChild.click()
 else if(results.firstElementChild)results.firstElementChild.focus()
 else field.select()
}
for(const link of triggers){
 link.addEventListener('click',e=>{
  if(e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return
  e.preventDefault()
  openFinder(document.querySelector('#query')?.value||'')
 })
 link.addEventListener('pointerenter',load)
 link.addEventListener('focus',load)
}
dialog.querySelector('form').addEventListener('submit',e=>{
 if(!rows&&!loading)return
 e.preventDefault()
 choose()
})
field.addEventListener('input',()=>{submitPending=false;render()})
dialog.querySelector('.if-close').onclick=()=>dialog.close()
dialog.addEventListener('click',e=>{
 const sample=e.target.closest('.if-examples button')
 if(sample){
  field.value=sample.textContent
  submitPending=false
  render()
  field.focus()
 }
 if(e.target===dialog){
  const r=dialog.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()
 }
})
dialog.addEventListener('keydown',e=>{
 if(e.isComposing)return
 if(e.key==='Escape'){e.preventDefault();dialog.close();return}
 if(!['ArrowDown','ArrowUp'].includes(e.key))return
 const options=[field,...results.children]
 const i=options.indexOf(e.target)
 if(i<0)return
 e.preventDefault()
 options[(i+(e.key==='ArrowDown'?1:-1)+options.length)%options.length].focus()
})
document.addEventListener('keydown',e=>{
 if(e.key!=='/'||e.ctrlKey||e.altKey||e.metaKey||e.isComposing||document.querySelector('dialog[open],.modal.show'))return
 if(e.target.isContentEditable||e.target.closest('input,textarea,select,[role="textbox"]'))return
 e.preventDefault()
 openFinder()
})
if(document.querySelector('.iw-find'))load()
if(location.pathname==='/shop'&&new URLSearchParams(location.search).get('show')==='search'){
 openFinder(document.querySelector('#query')?.value||'')
}
})()
