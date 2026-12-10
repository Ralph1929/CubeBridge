const ins = Array.from(document.querySelectorAll('input')).filter(e => e.offsetParent !== null
  && e.getBoundingClientRect().width > 400
  && e.getBoundingClientRect().top > 300
  && e.getBoundingClientRect().top < 500);
if (!ins.length) return 'NO_INPUT';
const el = ins[0];
const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
setter.call(el, 'file:///D:/CubeBridge/out/cube_script/f103_uart_i2c.ioc');
el.dispatchEvent(new Event('input', { bubbles: true }));
return el.value;
