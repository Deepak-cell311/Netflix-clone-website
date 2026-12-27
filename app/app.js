"use strict";
const el = id => document.getElementById(id);
let all=[], results=[], profile={saved:[],recommendations:[]}, busy=false, searchSeq=0;
async function api(path, options) {
  const res=await fetch(path, options);
  const data=await res.json();
  if(!res.ok) throw new Error(data.error || "Request failed");
  return data;
}
function node(tag,text,cls) {
  const n=document.createElement(tag);
  if(text) n.textContent=text;
  if(cls) n.className=cls;
  return n;
}
function card(m,reason) {
  const article=node("article",null,"card");
  article.append(node("div",m.title.split(" ").map(s=>s[0]).join(""),"poster "+m.color),
    node("h3",m.title),node("p",m.genre+" · "+m.year+" · "+m.minutes+" min","meta"),node("p",m.description));
  if(reason) article.append(node("p",reason,"reason"));
  const saved=profile.saved.includes(m.id);
  const button=node("button",saved?"✓ Remove":"＋ Save");
  button.setAttribute("aria-label",(saved?"Remove ":"Save ")+m.title);
  button.disabled=busy;
  button.onclick=async()=>{
    if(busy)return;
    busy=true;render();
    try {
      profile=await api("/api/watchlist",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({title_id:m.id,saved:!saved})});
      el("status").textContent=saved?"Removed "+m.title:"Saved "+m.title;
    } catch(err){el("status").textContent=err.message;}
    finally{busy=false;render();const replacement=Array.from(el("results").querySelectorAll("button")).find(b=>b.getAttribute("aria-label")===(saved?"Save ":"Remove ")+m.title);if(replacement)replacement.focus();}
  };
  article.append(button);return article;
}
function fill(id,items,empty) {
  el(id).replaceChildren(...(items.length?items:[node("p",empty)]));
}
function render(){
  fill("results",results.map(m=>card(m)),"No matching titles.");
  fill("watchlist",all.filter(m=>profile.saved.includes(m.id)).map(m=>card(m)),"Nothing saved yet.");
  fill("recommendations",profile.recommendations.map(r=>card(r.title,r.reason)),"You have discovered the entire catalog.");
}
el("search").addEventListener("input",async e=>{
  const seq=++searchSeq;
  try{const data=await api("/api/catalog?q="+encodeURIComponent(e.target.value));if(seq===searchSeq){results=data.titles;render();}}
  catch(err){el("status").textContent=err.message;}
});
async function init(){
  try{
    const [catalog,me]=await Promise.all([api("/api/catalog"),api("/api/me")]);
    all=catalog.titles;results=all;profile=me;render();
  }catch(err){el("status").textContent=err.message;}
}
init();
