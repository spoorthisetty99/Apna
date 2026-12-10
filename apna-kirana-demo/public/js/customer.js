(() => {
  const order = [
    {name:'Maggi 2-Minute Noodles',quantity:2,price:14,emoji:'🍜', note:''},
    {name:'Amul Taaza Milk',quantity:1,price:28,emoji:'🥛',note:'Alternative to Britannia'},
    {name:'Parle-G Gold',quantity:1,price:20,emoji:'🍪',note:'Your usual pick'}
  ];
  const root=document.getElementById('customer-order-items');
  const total=document.getElementById('customer-total');
  const thread=document.getElementById('customer-messages');
  let toastTimer;
  function notify(message){const node=document.getElementById('toast');node.textContent=message;node.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>node.classList.remove('show'),2400);}
  function render(){root.innerHTML=order.length?order.map(item=>`<div class="customer-order-item"><span>${item.emoji}</span><div><b>${item.name}</b><small>${item.quantity} × ₹${item.price}${item.note?` · ${item.note}`:''}</small></div><strong>₹${item.quantity*item.price}</strong></div>`).join(''):'<p class="empty-order">Nothing in your order yet. Tell us what you need!</p>';total.textContent=`₹${order.reduce((sum,item)=>sum+item.quantity*item.price,0)}`;}
  function addCustomerMessage(message){const row=document.createElement('div');row.className='customer-message-row';const bubble=document.createElement('div');bubble.className='customer-message';bubble.textContent=message;const time=document.createElement('time');time.innerHTML='10:43 AM <span>✓✓</span>';bubble.appendChild(time);row.appendChild(bubble);thread.appendChild(row);}
  function reply(message){const row=document.createElement('div');row.className='store-message-row';const avatar=document.createElement('div');avatar.className='store-small-avatar';avatar.textContent='AK';const bubble=document.createElement('div');bubble.className='store-message';bubble.textContent=message;const time=document.createElement('time');time.textContent='10:43 AM';bubble.appendChild(time);row.append(avatar,bubble);thread.appendChild(row);thread.scrollTop=thread.scrollHeight;}
  function send(message){if(!message.trim())return;addCustomerMessage(message);const lower=message.toLowerCase();const yes=/haan|yes|okay|ok|chalega|de do|bhej do/.test(lower);const no=/nahi|no milk|mat bhej|doodh nahi/.test(lower);if(yes&&!order.some(item=>item.name==='Amul Taaza Milk'))order.push({name:'Amul Taaza Milk',quantity:1,price:28,emoji:'🥛',note:'Alternative to Britannia'});if(no){const index=order.findIndex(item=>item.name.includes('Milk'));if(index>=0)order.splice(index,1);}const qty=lower.match(/\b(\d+)\s*(?:maggi|noodles)/);if(qty){const item=order.find(entry=>entry.name.startsWith('Maggi'));if(item)item.quantity=Number(qty[1]);else order.push({name:'Maggi 2-Minute Noodles',quantity:Number(qty[1]),price:14,emoji:'🍜'});}if(/biscuit|cookie/.test(lower)&&!order.some(item=>item.name==='Parle-G Gold'))order.push({name:'Parle-G Gold',quantity:1,price:20,emoji:'🍪',note:'Your usual pick'});render();setTimeout(()=>reply(yes?`Bilkul ji! Added. Your updated total is ₹${order.reduce((sum,item)=>sum+item.price*item.quantity,0)}. 😊`:no?`Theek hai ji, removed the milk. Your total is ₹${order.reduce((sum,item)=>sum+item.price*item.quantity,0)}.`:'Samajh gaya ji! I have updated your order. Anything else?'),400);}
  document.getElementById('customer-message-form').addEventListener('submit',event=>{event.preventDefault();const input=document.getElementById('customer-message-input');send(input.value);input.value='';});
  document.querySelectorAll('[data-customer-reply]').forEach(button=>button.addEventListener('click',()=>send(button.dataset.customerReply)));
  document.getElementById('change-address').addEventListener('click',()=>notify('Address updates will be available soon.'));
  document.getElementById('order-again').addEventListener('click',()=>{
    const past=[
      {name:'Amul Taaza Milk',quantity:1,price:28,emoji:'🥛',note:''},
      {name:'Parle-G Gold',quantity:1,price:20,emoji:'🍪',note:'Your usual pick'},
      {name:'Milk Bread',quantity:1,price:24,emoji:'🍞',note:''}
    ];
    past.forEach(item=>{const current=order.find(entry=>entry.name===item.name);if(current)current.quantity+=item.quantity;else order.push(item);});
    render();
    notify('Previous order added to your current order.');
    document.getElementById('customer-order-items').scrollIntoView({behavior:'smooth',block:'nearest'});
  });
  render();
})();
