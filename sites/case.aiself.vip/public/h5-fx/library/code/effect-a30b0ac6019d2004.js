// 冰晶数据柱 · 暗色 · AISELF
// 仅依赖本目录中的脚本与素材。页面卸载时调用 destroy()。
;(()=>{
'use strict'
const f={"id":"day-bars","title":"冰晶数据柱","kind":"day","origin":"campus","hint":"点选任一根柱子，同步强调对应的数字。用下方按钮换一组数据。"}, options=window.FX_SETTINGS, theme=options.theme
const art=k=>options.media[k], siteView=false, solo=true, showroom=false, autoplay=false
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;'), pad=i=>String(i).padStart(2,'0'), many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const icons={"logo":"M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5","campus":"m2 9 10-5 10 5-10 5z M6 11v6q6 5 12 0v-6 M22 9v7","star":"M11 3c.6 5.6 2.4 8 8 9-5.6.8-7.5 3.1-8 9-.8-5.9-2.5-8.2-8-9 5.5-1 7.2-3.4 8-9Z M19 2v5m-2.5-2.5h5","port":"M2 19q2 2 5 0 2 2 5 0 2 2 5 0 2 2 5 0M5 16 2 11l10-3 10 3-3 5M6 9V5h12v4M12 8v8M10 5V2h4v3","sun":"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19m0-14-1.5 1.5m-11 11L5 19","moon":"M21 14A9 9 0 0 1 10 3 9.1 9.1 0 1 0 21 14Z","pause":"M8 5v14m8-14v14","play":"M6 4l13 8-13 8z","full":"M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6","exit":"M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6","edit":"M14 5l5 5m-16 11 1-6L16 3q1.5-1.5 3 0l2 2q1.5 1.5 0 3L9 20z","prev":"M21 12H3m7-7-7 7 7 7","next":"M3 12h18M14 5l7 7-7 7","menu":"M8 6h13M8 12h13M8 18h13M3 6h.3M3 12h.3M3 18h.3","close":"m5 5 14 14M5 19 19 5","add":"M5 12h14M12 5v14","minus":"M5 12h14","home":"M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16","save":"M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5","load":"M12 15V3m-5 5 5-5 5 5M3 15v5h18v-5","copy":"M8 8h13v13H8zM16 5V3H3v13h2","check":"m4 12 6 6L21 6","zoom":"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6m-11-14v6m-3-3h6","reset":"M4 10a8 8 0 1 1 2 8M4 4v6h6","eye":"M2 12Q12-4 22 12 12 28 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0","down":"m5 9 7 7 7-7","magic":"m4 20 12-12 2 2L6 22ZM12 4V1M3 12h3M5 4l2 2m11 10 2 2M20 1v5m-2.5-2.5h5","pointer":"m4 3 6 18 3-8 8-3Z M14 14l6 6","book":"M12 6Q8 3 2 5V19Q8 17 12 20Q16 17 22 19V5Q16 3 12 6V20","codeBox":"M7 6 1 12l6 6m10-12 6 6-6 6M14 3l-4 18"}, icon=(key,cls='')=>`<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="${key==='pause'?3:1.75}" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[key]}"/></svg>`
document.documentElement.dataset.theme=theme

const uniMarks=["<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M128,32a96,96,0,1,0,96,96A96,96,0,0,0,128,32Zm16,112L80,176l32-64,64-32Z\" opacity=\"0.2\"></path><path d=\"M128,24A104,104,0,1,0,232,128,104.11,104.11,0,0,0,128,24Zm0,192a88,88,0,1,1,88-88A88.1,88.1,0,0,1,128,216ZM172.42,72.84l-64,32a8.05,8.05,0,0,0-3.58,3.58l-32,64A8,8,0,0,0,80,184a8.1,8.1,0,0,0,3.58-.84l64-32a8.05,8.05,0,0,0,3.58-3.58l32-64a8,8,0,0,0-10.74-10.74ZM138,138,97.89,158.11,118,118l40.15-20.07Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M224,128a96,96,0,1,1-96-96A96,96,0,0,1,224,128Z\" opacity=\"0.2\"></path><path d=\"M128,24h0A104,104,0,1,0,232,128,104.12,104.12,0,0,0,128,24Zm88,104a87.61,87.61,0,0,1-3.33,24H174.16a157.44,157.44,0,0,0,0-48h38.51A87.61,87.61,0,0,1,216,128ZM102,168H154a115.11,115.11,0,0,1-26,45A115.27,115.27,0,0,1,102,168Zm-3.9-16a140.84,140.84,0,0,1,0-48h59.88a140.84,140.84,0,0,1,0,48ZM40,128a87.61,87.61,0,0,1,3.33-24H81.84a157.44,157.44,0,0,0,0,48H43.33A87.61,87.61,0,0,1,40,128ZM154,88H102a115.11,115.11,0,0,1,26-45A115.27,115.27,0,0,1,154,88Zm52.33,0H170.71a135.28,135.28,0,0,0-22.3-45.6A88.29,88.29,0,0,1,206.37,88ZM107.59,42.4A135.28,135.28,0,0,0,85.29,88H49.63A88.29,88.29,0,0,1,107.59,42.4ZM49.63,168H85.29a135.28,135.28,0,0,0,22.3,45.6A88.29,88.29,0,0,1,49.63,168Zm98.78,45.6a135.28,135.28,0,0,0,22.3-45.6h35.66A88.29,88.29,0,0,1,148.41,213.6Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M225.94,161.94a48,48,0,0,1-67.88,0L128,128l30.06-33.94a48,48,0,0,1,67.88,67.88ZM30.06,94.06a48,48,0,0,0,67.88,67.88L128,128,97.94,94.06A48,48,0,0,0,30.06,94.06Z\" opacity=\"0.2\"></path><path d=\"M248,128a56,56,0,0,1-95.6,39.6l-.33-.35L92.12,99.55a40,40,0,1,0,0,56.9l8.52-9.62a8,8,0,1,1,12,10.61l-8.69,9.81-.33.35a56,56,0,1,1,0-79.2l.33.35,59.95,67.7a40,40,0,1,0,0-56.9l-8.52,9.62a8,8,0,1,1-12-10.61l8.69-9.81.33-.35A56,56,0,0,1,248,128Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M67.71,64.59l47.79,27.6L40.43,112,32.27,82a7.76,7.76,0,0,1,5.58-9.52ZM199.84,37.76a7.9,7.9,0,0,0-9.66-5.49L126.61,49.05,174.4,76.64,208,67.77Z\" opacity=\"0.2\"></path><path d=\"M216,104H102.09L210,75.51a8,8,0,0,0,5.68-9.84l-8.16-30a15.93,15.93,0,0,0-19.42-11.13L35.81,64.74a15.75,15.75,0,0,0-9.7,7.4,15.51,15.51,0,0,0-1.55,12L32,111.56c0,.14,0,.29,0,.44v88a16,16,0,0,0,16,16H208a16,16,0,0,0,16-16V112A8,8,0,0,0,216,104ZM192.16,40l6,22.07-22.62,6L147.42,51.83Zm-66.69,17.6,28.12,16.24-36.94,9.75L88.53,67.37Zm-79.4,44.62-6-22.08,26.5-7L94.69,89.4ZM208,200H48V120H208v80Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M195.88,60.12a96,96,0,1,0,0,135.76A96,96,0,0,0,195.88,60.12Zm-55.34,103h0l-36.68-6.69h0L91.32,121.3l24.14-28.41h0l36.68,6.69,12.54,35.12Z\" opacity=\"0.2\"></path><path d=\"M201.54,54.46A104,104,0,0,0,54.46,201.54,104,104,0,0,0,201.54,54.46ZM190.23,65.78a88.18,88.18,0,0,1,11,13.48L167.55,119,139.63,40.78A87.34,87.34,0,0,1,190.23,65.78ZM155.59,133l-18.16,21.37-27.59-5L100.41,123l18.16-21.37,27.59,5ZM65.77,65.78a87.34,87.34,0,0,1,56.66-25.59l17.51,49L58.3,74.32A88,88,0,0,1,65.77,65.78ZM46.65,161.54a88.41,88.41,0,0,1,2.53-72.62l51.21,9.35Zm19.12,28.68a88.18,88.18,0,0,1-11-13.48L88.45,137l27.92,78.18A87.34,87.34,0,0,1,65.77,190.22Zm124.46,0a87.34,87.34,0,0,1-56.66,25.59l-17.51-49,81.64,14.91A88,88,0,0,1,190.23,190.22Zm-34.62-32.49,53.74-63.27a88.41,88.41,0,0,1-2.53,72.62Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M216,136v80H40V88l64,48V88l64,48Z\" opacity=\"0.2\"></path><path d=\"M116,176a8,8,0,0,1-8,8H80a8,8,0,0,1,0-16h28A8,8,0,0,1,116,176Zm60-8H148a8,8,0,0,0,0,16h28a8,8,0,0,0,0-16Zm64,48a8,8,0,0,1-8,8H24a8,8,0,0,1,0-16h8V88a8,8,0,0,1,12.8-6.4L96,120V88a8,8,0,0,1,12.8-6.4l38.74,29.05L159.1,29.74A16.08,16.08,0,0,1,174.94,16h18.12A16.08,16.08,0,0,1,208.9,29.74l15,105.13s.08.78.08,1.13v72h8A8,8,0,0,1,240,216Zm-77.86-94.4,8.53,6.4h36.11L193.06,32H174.94ZM48,208H208V144H168a8,8,0,0,1-4.8-1.6l-14.4-10.8,0,0L112,104v32a8,8,0,0,1-12.8,6.4L48,104Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M192,144a64.33,64.33,0,0,1-2,16H66a64,64,0,1,1,126-16Z\" opacity=\"0.2\"></path><path d=\"M240,152H199.55a73.54,73.54,0,0,0,.45-8,72,72,0,0,0-144,0,73.54,73.54,0,0,0,.45,8H16a8,8,0,0,0,0,16H240a8,8,0,0,0,0-16ZM72,144a56,56,0,1,1,111.41,8H72.59A56.13,56.13,0,0,1,72,144Zm144,56a8,8,0,0,1-8,8H48a8,8,0,0,1,0-16H208A8,8,0,0,1,216,200ZM72.84,43.58a8,8,0,0,1,14.32-7.16l8,16a8,8,0,0,1-14.32,7.16Zm-56,48.84a8,8,0,0,1,10.74-3.57l16,8a8,8,0,0,1-7.16,14.31l-16-8A8,8,0,0,1,16.84,92.42Zm192,15.16a8,8,0,0,1,3.58-10.73l16-8a8,8,0,1,1,7.16,14.31l-16,8a8,8,0,0,1-10.74-3.58Zm-48-55.16,8-16a8,8,0,0,1,14.32,7.16l-8,16a8,8,0,1,1-14.32-7.16Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M224,118.31V200a8,8,0,0,1-8,8H40a8,8,0,0,1-8-8V118.31h0A191.14,191.14,0,0,0,128,144,191.08,191.08,0,0,0,224,118.31Z\" opacity=\"0.2\"></path><path d=\"M104,112a8,8,0,0,1,8-8h32a8,8,0,0,1,0,16H112A8,8,0,0,1,104,112ZM232,72V200a16,16,0,0,1-16,16H40a16,16,0,0,1-16-16V72A16,16,0,0,1,40,56H80V48a24,24,0,0,1,24-24h48a24,24,0,0,1,24,24v8h40A16,16,0,0,1,232,72ZM96,56h64V48a8,8,0,0,0-8-8H104a8,8,0,0,0-8,8ZM40,72v41.62A184.07,184.07,0,0,0,128,136a184,184,0,0,0,88-22.39V72ZM216,200V131.63A200.25,200.25,0,0,1,128,152a200.19,200.19,0,0,1-88-20.36V200H216Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M224,96a64,64,0,0,1-94.94,56L73,217A24,24,0,0,1,39,183L104,126.94a64,64,0,0,1,80-90.29L144,80l5.66,26.34L176,112l43.35-40A63.8,63.8,0,0,1,224,96Z\" opacity=\"0.2\"></path><path d=\"M226.76,69a8,8,0,0,0-12.84-2.88l-40.3,37.19-17.23-3.7-3.7-17.23,37.19-40.3A8,8,0,0,0,187,29.24,72,72,0,0,0,88,96,72.34,72.34,0,0,0,94,124.94L33.79,177c-.15.12-.29.26-.43.39a32,32,0,0,0,45.26,45.26c.13-.13.27-.28.39-.42L131.06,162A72,72,0,0,0,232,96,71.56,71.56,0,0,0,226.76,69ZM160,152a56.14,56.14,0,0,1-27.07-7,8,8,0,0,0-9.92,1.77L67.11,211.51a16,16,0,0,1-22.62-22.62L109.18,133a8,8,0,0,0,1.77-9.93,56,56,0,0,1,58.36-82.31l-31.2,33.81a8,8,0,0,0-1.94,7.1L141.83,108a8,8,0,0,0,6.14,6.14l26.35,5.66a8,8,0,0,0,7.1-1.94l33.81-31.2A56.06,56.06,0,0,1,160,152Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M168,144a40,40,0,1,1-40-40A40,40,0,0,1,168,144ZM64,56A32,32,0,1,0,96,88,32,32,0,0,0,64,56Zm128,0a32,32,0,1,0,32,32A32,32,0,0,0,192,56Z\" opacity=\"0.2\"></path><path d=\"M244.8,150.4a8,8,0,0,1-11.2-1.6A51.6,51.6,0,0,0,192,128a8,8,0,0,1,0-16,24,24,0,1,0-23.24-30,8,8,0,1,1-15.5-4A40,40,0,1,1,219,117.51a67.94,67.94,0,0,1,27.43,21.68A8,8,0,0,1,244.8,150.4ZM190.92,212a8,8,0,1,1-13.85,8,57,57,0,0,0-98.15,0,8,8,0,1,1-13.84-8,72.06,72.06,0,0,1,33.74-29.92,48,48,0,1,1,58.36,0A72.06,72.06,0,0,1,190.92,212ZM128,176a32,32,0,1,0-32-32A32,32,0,0,0,128,176ZM72,120a8,8,0,0,0-8-8A24,24,0,1,1,87.24,82a8,8,0,1,0,15.5-4A40,40,0,1,0,37,117.51,67.94,67.94,0,0,0,9.6,139.19a8,8,0,1,0,12.8,9.61A51.6,51.6,0,0,1,64,128,8,8,0,0,0,72,120Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M192,112a80,80,0,1,1-80-80A80,80,0,0,1,192,112Z\" opacity=\"0.2\"></path><path d=\"M229.66,218.34,179.6,168.28a88.21,88.21,0,1,0-11.32,11.31l50.06,50.07a8,8,0,0,0,11.32-11.32ZM40,112a72,72,0,1,1,72,72A72.08,72.08,0,0,1,40,112Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M208,104a79.86,79.86,0,0,1-30.59,62.92A24.29,24.29,0,0,0,168,186v6a8,8,0,0,1-8,8H96a8,8,0,0,1-8-8v-6a24.11,24.11,0,0,0-9.3-19A79.87,79.87,0,0,1,48,104.45C47.76,61.09,82.72,25,126.07,24A80,80,0,0,1,208,104Z\" opacity=\"0.2\"></path><path d=\"M176,232a8,8,0,0,1-8,8H88a8,8,0,0,1,0-16h80A8,8,0,0,1,176,232Zm40-128a87.55,87.55,0,0,1-33.64,69.21A16.24,16.24,0,0,0,176,186v6a16,16,0,0,1-16,16H96a16,16,0,0,1-16-16v-6a16,16,0,0,0-6.23-12.66A87.59,87.59,0,0,1,40,104.49C39.74,56.83,78.26,17.14,125.88,16A88,88,0,0,1,216,104Zm-16,0a72,72,0,0,0-73.74-72c-39,.92-70.47,33.39-70.26,72.39a71.65,71.65,0,0,0,27.64,56.3A32,32,0,0,1,96,186v6h64v-6a32.15,32.15,0,0,1,12.47-25.35A71.65,71.65,0,0,0,200,104Zm-16.11-9.34a57.6,57.6,0,0,0-46.56-46.55,8,8,0,0,0-2.66,15.78c16.57,2.79,30.63,16.85,33.44,33.45A8,8,0,0,0,176,104a9,9,0,0,0,1.35-.11A8,8,0,0,0,183.89,94.66Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M223.69,42.18l-58.22,192a8,8,0,0,1-14.92,1.25L108,148,20.58,105.45a8,8,0,0,1,1.25-14.92l192-58.22A8,8,0,0,1,223.69,42.18Z\" opacity=\"0.2\"></path><path d=\"M227.32,28.68a16,16,0,0,0-15.66-4.08l-.15,0L19.57,82.84a16,16,0,0,0-2.49,29.8L102,154l41.3,84.87A15.86,15.86,0,0,0,157.74,248q.69,0,1.38-.06a15.88,15.88,0,0,0,14-11.51l58.2-191.94c0-.05,0-.1,0-.15A16,16,0,0,0,227.32,28.68ZM157.83,231.85l-.05.14,0-.07-40.06-82.3,48-48a8,8,0,0,0-11.31-11.31l-48,48L24.08,98.25l-.07,0,.14,0L216,40Z\"></path></svg>","<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1em\" height=\"1em\" fill=\"currentColor\" viewBox=\"0 0 256 256\" aria-hidden=\"true\"><path d=\"M216,113.07v53.22a8,8,0,0,1-2,5.31c-11.3,12.59-38.9,36.4-86,36.4s-74.68-23.81-86-36.4a8,8,0,0,1-2-5.31V113.07L128,160Z\" opacity=\"0.2\"></path><path d=\"M251.76,88.94l-120-64a8,8,0,0,0-7.52,0l-120,64a8,8,0,0,0,0,14.12L32,117.87v48.42a15.91,15.91,0,0,0,4.06,10.65C49.16,191.53,78.51,216,128,216a130,130,0,0,0,48-8.76V240a8,8,0,0,0,16,0V199.51a115.63,115.63,0,0,0,27.94-22.57A15.91,15.91,0,0,0,224,166.29V117.87l27.76-14.81a8,8,0,0,0,0-14.12ZM128,200c-43.27,0-68.72-21.14-80-33.71V126.4l76.24,40.66a8,8,0,0,0,7.52,0L176,143.47v46.34C163.4,195.69,147.52,200,128,200Zm80-33.75a97.83,97.83,0,0,1-16,14.25V134.93l16-8.53ZM188,118.94l-.22-.13-56-29.87a8,8,0,0,0-7.52,14.12L171,128l-43,22.93L25,96,128,41.07,231,96Z\"></path></svg>"];
const campusFlight=(()=>{
// Campus flight and paper highlights, in viewport coordinates.
const TAU=2*Math.PI
const mix=(a,b,t)=>a+(b-a)*t
const sat=x=>Math.min(1,Math.max(0,x))
const out=x=>1-Math.pow(1-sat(x),3)
function dot(c,x,y,r,fill){
 c.fillStyle=fill;c.beginPath();c.arc(x,y,r,0,TAU);c.fill()
}
function bloom(c,x,y,r,rgb,alpha,aspect=1){
 if(alpha<.002||r<.01)return
 c.save();c.translate(x,y);c.scale(1,aspect)
 const g=c.createRadialGradient(0,0,0,0,0,r)
 for(const [at,a] of [[0,alpha],[.12,alpha*.72],[.46,alpha*.2],[1,0]])g.addColorStop(at,'rgba('+rgb+','+a+')')
 c.fillStyle=g;c.fillRect(-r,-r,2*r,2*r);c.restore()
}
function glint(c,x,y,r,col,alpha){
 if(r<=.05||alpha<=0)return
 c.save();c.globalAlpha=sat(alpha);c.translate(x,y);c.fillStyle=col
 c.beginPath();c.moveTo(-r*1.62,0);c.quadraticCurveTo(-.09*r,-.04*r,0,-r)
 c.quadraticCurveTo(.06*r,-.06*r,r*1.62,0);c.quadraticCurveTo(.1*r,.03*r,0,r)
 c.quadraticCurveTo(-.06*r,.04*r,-r*1.62,0);c.fill();c.restore()
}
function line(c,a,b,stroke,size){
 c.lineWidth=size;c.strokeStyle=stroke;c.beginPath();c.moveTo(...a);c.lineTo(...b);c.stroke()
}
function plane(c,x,y,s,pitch,bank,yaw){
 const v=[[104,0,0],[-57,4,-71],[-48,1,0],[-61,3,78],[-29,31,0],[-36,0,12]]
 const points=v.map(([a,b,z])=>{
  const Z=z*Math.cos(bank)-b*Math.sin(bank),Y=b*Math.cos(bank)+z*Math.sin(bank)
  const X=a*Math.cos(yaw)-Z*Math.sin(yaw),D=610/(610+Z*Math.cos(yaw)+a*Math.sin(yaw))
  return [D*X,D*Y]
 })
 c.save();c.translate(x,y);c.rotate(pitch);c.scale(s,s)
 function face(index,start,finish){
  const g=c.createLinearGradient(-57,0,90,0);g.addColorStop(0,start);g.addColorStop(1,finish)
  c.beginPath();index.forEach((k,i)=>{if(i)c.lineTo(...points[k]);else c.moveTo(...points[k])});c.closePath()
  c.fillStyle=g;c.fill();c.strokeStyle='#2176c5bb';c.lineWidth=.78;c.stroke()
 }
 face([0,1,2],'#bde6ff','#fffdf0')
 face([0,2,4],'#2257c7','#317add')
 face([0,4,5],'#2068dc','#75c2fc')
 face([0,5,3],'#73c3ff','#f1fdff')
 line(c,points[3],points[0],'#fffbea',1.45)
 line(c,points[5],points[0],'#2a78d3',1.55)
 c.restore()
}
function airborne(c,t,w,h,dx,dy){
 const mobile=w/h<=.9,scale=Math.min(w/1170,h/724),a=mobile?.63:.392,b=mobile?.559:.464
 const u=sat((t-.55)/2.41)
 if(!u)return
 const f=u*u*(3-2*u),s=scale*(.37+.34*f)
 const endX=w*a+scale*(8*Math.sin(t*1.22)+dx*31)
 const endY=h*b+scale*(6*Math.sin(t*1.89)+dy*16)
 const path=z=>{
  const phase=sat((z-.22)/.62)*TAU
  const r=scale*(mobile?31:39)
  return [mix(-.08*w,endX,z)+r*2.49*Math.sin(phase),mix(h*(mobile?.625:.58),endY,z)+r*.78*(Math.cos(phase)-1)+scale*10*Math.sin(z*TAU)]
 }
 const [x,y]=path(f),[xp,yp]=path(f-.002)
 c.save()
 c.strokeStyle='#2273c7a0';c.lineWidth=Math.max(1.18,scale*2.12)
 c.lineCap='round';c.setLineDash([scale*6.4,scale*8.8]);c.lineDashOffset=-scale*t*11
 c.beginPath()
 for(let k=0;k<=128;k++)c.lineTo(...path(k/128*f))
 c.stroke();c.setLineDash([])
 for(let j=0;j<9;j++){
   const z=(j*.182+t*.19)%1
   const [X,Y]=path(f*z)
   glint(c,X+Math.sin(j)*scale*8,Y+scale*(11+7*Math.cos(t*1.3+j)),scale*4.6,j%3?'#fff':'#f9be3e',Math.sin(z*Math.PI)*.84)
 }
 const angle=Math.atan2(yp-y,x-xp)
 c.shadowColor='#255c9d47';c.shadowOffsetY=6*scale;c.shadowBlur=10*scale
 plane(c,x,y,s,angle-.19+.053*Math.sin(t*1.6),.492+.12*Math.cos(t*1.82)+dx*.11,.33+.09*Math.sin(t))
 c.restore()
}
function leaves(c,x,y,w,h,t,v,scale){
 const f=(y+t*(.021+v*.021))%1
 const X=(x<.5?1:-1)*((.04+.13*v)*w+scale*35*Math.sin(t*.52+y*60))+(x<.5?0:w)
 const Y=h*(.04+f*.94)
 c.save();c.translate(X,Y);c.rotate(x*46+f*4+Math.sin(t*1.41+x))
 c.scale(scale*(8+7*v),scale*(7+10*v)*Math.cos(f*15+x*21));c.globalAlpha=.84*Math.sin(f*Math.PI)
 c.fillStyle=x<.35?'#bdd752':'#76bb59'
 c.beginPath();c.moveTo(-1,0);c.quadraticCurveTo(.2,-.86,1,0);c.quadraticCurveTo(-.1,.93,-1,0);c.fill()
 c.strokeStyle='#fffbb0';c.lineWidth=.078;c.beginPath();c.moveTo(-1,0);c.quadraticCurveTo(0,-.15,.77,0);c.stroke()
 c.restore()
}
function spark(c,t,x,y,L,bits){
 const a=t-.8
 if(a<0)return
 c.save();c.globalCompositeOperation='source-over'
 const q=sat(a/.22),X=x+L*(.34-.64*q),Y=y+L*(-.42+.86*q)
 if(a<.30){
   bloom(c,X,Y,L*.51,'248,171,34',.94)
   glint(c,X,Y,.39*L,'#fff2cc',.93)
 }
 const impact=a-.098
 if(impact>0&&impact<1.18){
  const progress=out(impact/1.18),alpha=1-progress
  bloom(c,x,y,L*2.25,'255,159,40',.16*alpha)
  bloom(c,x,y,L*6.32,'255,203,113',.41*alpha,.017)
  for(let i=0;i<72;i++){
   const [f,b,v,k]=bits[i],a=f*TAU
   const m=L*(.44+b*b*2.4)*progress,h=m*(1-.087*v)
   const X=Math.cos(a),Y=Math.sin(a)*.76,drop=impact*impact*L*.38
   c.globalAlpha=alpha*(.38+k*.62)
   line(c,[x+X*h,y+Y*h+drop],[x+X*m,y+Y*m+drop],i%3?'#ffb72c':'#1479cd',(.55+2.28*v)*L/110)
  }
 }
 c.globalAlpha=1
 const flare=Math.sin((t-1.42)*1.9)**10
 if(t>1.42){bloom(c,x,y,L*.70,'255,158,44',.145+.13*flare);glint(c,x+.275*L,y-.39*L,L*.145,'#fff7b6',.18+.78*flare)}
 c.restore()
}
return (c,t,w,h,x,y,dx,dy,length)=>{
 let seed=9741
 const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296)
 const bits=Array.from({length:175},()=>[rand(),rand(),rand(),rand()])

 const unit=Math.min(w/1000,h/650)
  airborne(c,t,w,h,dx,dy)
  for(let j=0;j<108;j++){
    const [a,b,v,k]=bits[j]
    if(j<14)leaves(c,a,b,w,h,t,v,unit)
    const z=.5+.5*Math.sin(t*(1.32+k)+28*a)
    if(a>.16&&a<.84&&b<.46)continue
    const X=w*a+unit*Math.sin(t*.51+b*8)*13,Y=b*h+unit*Math.cos(t*.61+k*4)*16
    if(j%4===0)glint(c,X,Y,unit*(2+k*6),'#fff',z*.94)
    else dot(c,X,Y,unit*(.86+v*1.5),'rgba(255,255,247,'+z*.76+')')
  }

 spark(c,t,x,y,length,bits)
 }
})();

function sceneArt(key,tone){
 if(tone==='light')return key
 if(key==='day-carlab'||key==='day-quad')return 'fx-'+key.slice(4)
 return key.replace(/^day-/,'night-').replace(/^campus-light-/,'campus-dark-')
}

function nightFlightScene(farewell=false){
 const plane=new Image()
 plane.src=art('campus-dark-plane')
 return (g,t,w,h,x,y,dx,dy,len)=>{
  const z=Math.min(1,Math.max(0,(t-.42)/2.65)),a=z*z*(3-2*z),u=w/1100
  const route=k=>farewell?
   [w*(.433+.394*k+.05*Math.sin(k*7.3)),h*(.364-.188*k+.041*Math.sin(10*k))+Math.sin(t*1.5)*u*5*k]:
   [w*(-.05+(.47+dx*.045)*k+.056*Math.sin(k*7.3)),h*(.647-.067*k+.035*Math.sin(10*k)+.023*dy*k)+Math.sin(t*1.63)*u*5*k]
  g.save();g.globalCompositeOperation='lighter'
  for(let i=0;i<96;i++){
   const px=(.23+i*.627)%1*w,py=(.36+i*.3729+.019*t)%1*h
   const r=(.45+.4*Math.sin(i+t))*w/520
   g.fillStyle=i%3?'#ffcc788c':'#82e3ffb0'
   g.beginPath();g.arc(px,py,r,0,Math.PI*2);g.fill()
  }
  if(a>0){
   g.setLineDash([5*u,8*u]);g.lineDashOffset=-t*12*u
   g.lineWidth=1.7*u;g.strokeStyle='#ffcd75ea';g.beginPath()
   for(let j=0;j<=140;j++)g.lineTo(...route(a*j/140))
   g.stroke();g.setLineDash([])
   for(let i=0;i<22;i++){
    const [X,Y]=route(a*((t*.31+i*.127)%1))
    g.fillStyle=i%2?'#ffe6a9':'#aff5ff';g.fillRect(X,Y,2*u,2*u)
   }
   const [px,py]=route(a),[bx,by]=route(a-.003)
   g.save();g.translate(px,py);g.rotate(Math.atan2(py-by,px-bx)+.53);g.shadowColor='#ffac35';g.shadowBlur=16*u
   if(plane.naturalWidth)g.drawImage(plane,-55*u,-36*u,110*u,72*u)
   g.restore()
  }
  if(t>.8&&t<2.23){
   const f=(t-.8)/1.43
   g.lineWidth=u*1.6;g.globalAlpha=(1-f)**2
   for(let j=0;j<85;j++){
    const k=j*2.4,d=(.36+(j*.681)%1)*len*(1-(1-f)**4)*2
    g.strokeStyle=j%2?'#ffb143':'#60eafa';g.beginPath();g.moveTo(x+d*.88*Math.cos(k),y+d*.72*Math.sin(k));g.lineTo(x+d*Math.cos(k),y+d*.82*Math.sin(k));g.stroke()
   }
  }
  g.restore()
 }
}

function mountNightFarewell({node,host,on,loop,sized,paused}){
 let box
 const flight=nightFlightScene(true)
 sized(node,(g,w,h)=>box={g,w,h})
 const replay=loop(t=>{
  if(!box)return
  const {g,w,h}=box
  g.clearRect(0,0,w,h)
  flight(g,t,w,h,.72*w,.21*h,.1,0,w*.04)
  g.save();g.globalCompositeOperation='lighter'
  for(let j=0;j<3;j++){
   const p=(t*.23+j*.37)%1,x=w*(.48+j*.194),y=h*(.21+.13*(j%2)),R=w*(.09+j*.016)*(1-(1-p)**3)
   g.globalAlpha=Math.sin(Math.PI*p)**.75
   for(let k=0;k<57;k++){
    const a=k*2.399963,d=R*(.48+(k*.137)% .52)
    g.strokeStyle=k%4?'#ffd474':'#64dbff';g.lineWidth=w*.0014;g.beginPath()
    g.moveTo(x+.79*d*Math.cos(a),y+.79*d*Math.sin(a)+p*p*h*.1)
    g.lineTo(x+d*Math.cos(a),y+d*Math.sin(a)+p*p*h*.113);g.stroke()
   }
  }
  g.restore()
 },paused()?3.45:0)
 on(host,'click',()=>{if(!paused()){replay(0);host.getAnimations({subtree:true}).forEach(a=>a.currentTime=0)}})
}

function mountCampusScene({host,id,night,q,on,put,attach,loop,xy,sized,canvas,bg,paused}){
 const list=selector=>[...host.querySelectorAll(selector)]
 const mode=night?'dark':'light',keyFor=k=>sceneArt('day-'+k,mode)
 const image=k=>art(keyFor(k))
 const sky=(key,cl='')=>bg(keyFor(key),'uniArt '+cl)
 const ray='<svg class="paceRay" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d="M0 100V2Q0 0 3 0H100" pathLength="100" fill="none" vector-effect="non-scaling-stroke" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"/></svg>'
 const sparkles=()=>{
  let g,w,h
  sized(q('.fxScreen'),(ctx,W,H)=>{g=ctx;w=W;h=H})
  loop(t=>{
   if(!g)return
   g.clearRect(0,0,w,h)
   for(let i=0;i<42;i++){
    const x=w*((.13+i*.629)%1+.008*Math.cos(i+t)),y=h*((.61+i*.389+t*.018)%1),r=(i%3+1)*w/1430
    const a=(.5+.5*Math.sin(t*1.5+i*7.5))*.8
    g.globalAlpha=a;g.fillStyle=i%3?'#fff':'#fdbd40'
    g.beginPath();g.moveTo(x-r*3,y);g.quadraticCurveTo(x,y,x,y-4*r);g.quadraticCurveTo(x,y,x+r*3,y);g.quadraticCurveTo(x,y,x,y+r*4);g.quadraticCurveTo(x,y,x-3*r,y);g.fill()
   }
   g.globalAlpha=1
  })
 }
 if(id==='day-album'){
  const cards=[
   ['tailor','tailorsky','西装定制','场合变少','西装做得合身，为什么订单少了？','先问一问，大家上次穿正装是什么时候。'],
   ['stream','streamsky','跨境直播','时差','直播间的观众，几点才有空？','在他们下班时开播，算一算主播几点起床。'],
   ['network','packetsky','流量分发','入口变了','同一条消息，为什么有人收不到？','换一个入口，看看信息经过了哪几个平台。'],
   ['charging','parksky','园区充电','车位已满','充电桩还空着，为什么车主在排队？','先看停车位，再看充电设备。']
  ]
  put(cards.map(c=>sky(c[1],'uniSky')).join('')+`<div class="uniWash"></div><div class="uniAlbumHead"><small>四次尝试里，哪一次最让你好奇？</small><h3></h3></div><svg class="uniStitch" viewBox="0 0 1000 560"><path d="M-10 354Q195 485 445 308T1010 280 M762 147q132 36 78-14t64 20" stroke-dasharray="4 6" fill="none" stroke="#1d67ba94" stroke-width="2"/></svg>${bg('campus-'+mode+'-plane','uniDart')}<div class="uniAlbum">${cards.map(([k,,label,stamp],i)=>`<button class="uniCard" style="--angle:${[-6,4,-4,6][i]}deg;--k:${i}" aria-label="${label}"><span class="uniPrint"><img draggable="false" src="${image(k)}" alt=""><strong>${stamp}</strong></span><span class="uniSign"><i>${pad(i+1)}</i>${label}</span></button>`).join('')}</div><p class="uniAlbumNote" aria-live="polite"></p>${canvas}`)
  const items=list('.uniCard'),backs=list('.uniSky')
  let selected=-1
  const pick=i=>{
   const current=selected===i
   if(current){host.classList.toggle('photoOpen');return}
   host.classList.remove('photoOpen')
   items.forEach((b,k)=>{
    b.setAttribute('aria-pressed',k===i)
    backs[k].style.opacity=Number(k===i)
   })
   const text=cards[i][4],j=text.indexOf('，')+1
   q('h3').innerHTML=text.slice(0,j)+'<em>'+text.slice(j)+'</em>'
   q('.uniAlbumNote').textContent=cards[i][5]
   selected=i
  }
  items.forEach((b,i)=>on(b,'click',()=>pick(i)))
  on(host,'click',e=>{if(!e.target.closest('.uniCard'))host.classList.remove('photoOpen')})
  pick(0);sparkles()
 }else if(id==='day-plane'){
  const scene=()=>sky('quad')+`<div class="uniQuote"><b>写完一份讲稿</b><svg class="goldMark" viewBox="0 0 90 90" aria-label="不等于"><g fill="none" stroke="#ed5f27" stroke-width="8" stroke-linecap="round"><path pathLength="1" d="M12 37L77 29"/><path pathLength="1" d="M10 62L73 55"/><path pathLength="1" d="M68 9L23 82"/></g></svg><b>讲好一个故事<svg viewBox="0 0 500 19" preserveAspectRatio="none"><path d="M2 15Q242 0 497 7Q290 1 84 15" stroke="#ffd527" stroke-width="7" fill="none" pathLength="1"/></svg></b></div><p class="uniUnder">试讲一次，才知道观众在哪一刻会抬头。</p>`+canvas
  put(scene())
  let ctx,w,h,dx=0,dy=0,ax=0,ay=0
  const nightFlight=night?nightFlightScene():null
  sized(q('canvas'),(g,a,b)=>{ctx=g;w=a;h=b})
  const jumpTo=loop(t=>{
   if(!ctx)return
   const mark=q('.goldMark').getBoundingClientRect(),rect=host.getBoundingClientRect()
   if(!rect.width||!rect.height)return
   dx+=(ax-dx)*.11;dy+=(ay-dy)*.11;ctx.clearRect(0,0,w,h)
   ;(night?nightFlight:campusFlight)(ctx,t,w,h,(mark.left-rect.left+mark.width/2)*w/rect.width,(mark.top-rect.top+mark.height/2)*h/rect.height,dx,dy,mark.width*w/rect.width)
  },paused()?5.35:0)
  on(host,'pointermove',e=>{const [x,y]=xy(e);ax=2*x-1;ay=2*y-1})
  on(host,'pointerleave',()=>ax=ay=0)
  on(host,'click',()=>{if(!paused()){jumpTo(0);host.getAnimations({subtree:true}).forEach(a=>{a.currentTime=0;a.play()})}})
 }else if(id==='day-lens'){
  put(sky('carlab')+`<div class="uniMist"></div><h3 class="uniQuestion">${night?'车身之下，':'车轮里面，'}<em>藏着什么？</em></h3><div class="uniGuide"><small>01　${night?'看传动':'看悬架'}</small><b>让视线跟着放大镜走</b><p>${night?'沿着剖开的一侧，找到传动轴。<br>再向上移动，看看发动机的构造。':'沿着车轮向上，找到减震弹簧。<br>沿车身往后，看看电池装在哪里。'}</p></div><div class="uniLens" style="background-image:url('${image('carlab')}')"></div><span class="uniMag">${icon('zoom')} 2.15 ×</span>`)
  const lens=q('.uniLens'),pic=q('.uniArt')
  let x=night?.8:.69,y=night?.673:.47,manual=false
  function move(a,b){
   x=a;y=b
   const w=host.clientWidth,h=host.clientHeight,k=Math.max(w/(pic.naturalWidth||3),h/(pic.naturalHeight||2))
   const W=(pic.naturalWidth||3)*k,H=(pic.naturalHeight||2)*k
   lens.style.left=x*100+'%';lens.style.top=y*100+'%'
   lens.style.backgroundSize=`${2.15*W}px ${2.15*H}px`
   lens.style.backgroundPosition=`${lens.clientWidth/2-2.15*(w*x+(W-w)*.5)}px ${lens.clientHeight/2-2.15*(h*y+(H-h)*.5)}px`
  }
  const resize=()=>move(x,y)
  const observer=new ResizeObserver(resize);observer.observe(host);attach(()=>observer.disconnect())
  on(pic,'load',resize);resize()
  loop(t=>{if(!manual)move((night?.794:.688)+.034*Math.sin(t*.75),(night?.66:.485)+.039*Math.sin(t*.85))})
  const steer=e=>{manual=true;move(...xy(e))}
  on(host,'pointerdown',steer);on(host,'pointermove',steer)
 }else if(id==='day-flow'){
  const steps=[['提问','抛出问题','你会先讲哪一个故事？'],['选择','观众点选','让台下的人选一张照片。'],['观察','放大细节','把视线引到一处关键细节。'],['验证','比较数据','请观众说出数字的变化。'],['行动','带走方法','下一场演讲，你想先试哪一步？']]
  put(canvas+`<h3 class="uniFlowTitle">从一个问题开始，<em>到一次行动结束。</em></h3><div class="uniSteps">${steps.map(([s,d],i)=>`<button class="uniStep agStep" style="left:${[10,26,42,59,82][i]}%;top:${[47,44,42,40,46][i]}%;--size:${[5,5.4,5.8,6.4,16][i]}cqw"><span class="uniSun" data-sun><i>${pad(i+1)}</i></span><strong>${s}</strong><small>${d}</small></button>`).join('')}</div><div class="uniClaim" aria-live="polite"></div>`)
  const nodes=list('.uniStep')
  let fx
  function pick(i){
   nodes.forEach((b,k)=>b.setAttribute('aria-pressed',i===k))
   q('.uniClaim').innerHTML=`<small>${pad(i+1)}　${steps[i][1]}</small><b>${steps[i][2]}</b>`
  }
  const launch=()=>{
   fx?.dispose();delete host.dataset.resolved;pick(4)
   fx=FX.entrySky(host,q('canvas'),{night,duel:false,still:paused()})
  }
  nodes.forEach((b,i)=>on(b,'click',()=>pick(i)))
  on(host,'click',e=>{if(!e.target.closest('.uniStep'))launch()})
  launch();attach(()=>fx.dispose(),v=>fx.pause(v))
 }else if(id==='day-bars'){
  const series=[['bell','四次试讲，每次用了多久？',['初稿','删减','换图','定稿'],[48,36,22,12]],['laps','十二分钟，怎么分配？',['开场','故事','演示','结尾'],[2,3,6,1]]]
  put(`<div class="uniGraph"></div><div class="uniChoices"><button>试讲时长</button><button>段落用时</button></div>${canvas}`)
  const tabs=list('.uniChoices button')
  function load(k){
   const [key,title,labels,nums]=series[k]
   q('.uniGraph').innerHTML=sky(key)+`<h3>${title}</h3><div class="pacePlot">${nums.map((v,i)=>`<button type="button" class="paceColumn" aria-label="${labels[i]}，${v} 分钟" style="--k:${i};--bar:${v/Math.max(...nums)*80}%"><span class="paceGlass"><b>${v} 分</b>${ray}<i></i></span></button>`).join('')}</div><div class="uniLegend">${labels.map((title,i)=>`<span>${title} <b>${nums[i]} 分</b></span>`).join('')}</div>`
   tabs.forEach((b,i)=>b.setAttribute('aria-pressed',k===i))
   const cols=list('.paceColumn'),legends=list('.uniLegend span')
   let current=-1
   cols.forEach((b,i)=>on(b,'click',()=>{
    current=current===i?-1:i
    cols.forEach((col,j)=>{col.setAttribute('aria-pressed',j===current);legends[j].classList.toggle('lit',j===current)})
   }))
  }
  tabs.forEach((t,i)=>on(t,'click',()=>load(i)))
  load(0);sparkles()
 }else if(id==='day-clock'){
  const dates=[['09.01','第一次试讲',10,'09.11','第二次试讲'],['09.11','第二次试讲',6,'09.17','彩排'],['09.17','彩排',2,'09.19','正式演讲']]
  put(sky('sprint')+`<h3 class="uniTimeHead">离下一次上台，还有多久？</h3><button class="uniTime" aria-label="切换排练日期"><span></span><div class="uniDial"><svg viewBox="-110 -110 220 220" fill="none" stroke="currentColor"><circle r="96" opacity=".62" pathLength="120" stroke-dasharray=".28 1.72" stroke-width="5"/><circle r="95" pathLength="120" stroke-dasharray=".56 9.44" stroke-width="11"/><circle r="85" stroke-width=".85" opacity=".3"/><circle r="103" stroke-width=".4" opacity=".5"/><circle class="uniSweep" pathLength="100" r="103" stroke-width="1.4" stroke-linecap="round" stroke-dasharray="35 5 8 2 35 5 8 2"/><circle class="uniPulse" r="81" pathLength="100" stroke-width="1.5" stroke-dasharray="10 40"/></svg><b></b></div><span></span></button><div class="uniDateNav">${dates.map((d,i)=>`<button aria-label="第${i+1}段排练"></button>`).join('')}</div>`+canvas)
  let current=0
  const draw=k=>{
   const d=dates[k]
   current=k;list('.uniTime span').forEach((s,i)=>s.innerHTML=`<time>${d[i*3]}</time>${d[i*3+1]}`)
   q('.uniDial b').innerHTML=`<em>${d[2]}</em><small>天</small>`
   list('.uniDateNav button').forEach((b,i)=>b.setAttribute('aria-pressed',i===k))
  }
  on(q('.uniTime'),'click',()=>draw((current+1)%dates.length))
  list('.uniDateNav button').forEach((b,i)=>on(b,'click',()=>draw(i)));draw(0);sparkles()
 }else if(id==='day-wings'){
  put(bg('campus-'+mode+'-incubate','chapterScene')+`<div class="uniFinalWash"></div><div class="uniGraduates"><small>${uniMarks[12]}　下一场演讲</small><h3>今天选的设计，<br><em>明天就能用。</em></h3><p>带走一个你喜欢的动作，<br>用它讲自己的故事。</p><b>谢谢大家<svg viewBox="0 0 225 24"><path d="M1 20Q69 5 181 8L139 12L220 6" pathLength="1" fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.9"/></svg></b></div>`+canvas)
  const node=q('canvas');node.dataset.plane=art('campus-'+mode+'-plane')
  if(night){mountNightFarewell({node,host,on,loop,sized,paused});return}
  const fx=FX.paintChapter(node,5,paused(),'day')
  attach(()=>fx.destroy(),v=>fx.update(!v))
  on(host,'click',()=>{if(!paused()){fx.seek(0);host.getAnimations({subtree:true}).forEach(a=>a.currentTime=0)}})
 }
}

function engine(host,id,stopped=false){
 const q=s=>host.querySelector(s),releases=[],signal=new AbortController()
 let dead=false,held=stopped,animate=null,rewind=null,controls=[]
 const on=(node,evt,fn)=>node.addEventListener(evt,fn,{signal:signal.signal})
 const attach=(kill,pause)=>{if(kill)releases.push(kill);if(pause)controls.push(pause)}
 const bg=(key,cls='')=>`<img class="fxPhoto ${cls}" draggable="false" alt="" src="${art(key)}">`
 const canvas='<canvas class="fxScreen" aria-hidden="true"></canvas>'
 const put=s=>{host.innerHTML=s}
 const area=()=>host.getBoundingClientRect()
 const xy=e=>{const r=area();return [(e.clientX-r.x)/r.width,(e.clientY-r.y)/r.height]}
 function loop(draw,initial=0){
  let tm=initial,prev=-1,frame=0,raf=0
  function play(now){
   raf=0
   if(held||dead||document.hidden)return
   if(now-frame>29){
    tm+=prev<0?0:Math.min(.08,(now-prev)/1000)
    prev=frame=now;draw(tm)
   }
   raf=requestAnimationFrame(play)
  }
  function sync(){cancelAnimationFrame(raf);prev=-1;if(!held&&!document.hidden)raf=requestAnimationFrame(play)}
  on(document,'visibilitychange',sync)
  draw(tm);sync();attach(()=>cancelAnimationFrame(raf),sync)
  return v=>{tm=v;draw(tm)}
 }
 function sized(node,draw){
  const update=()=>{const w=host.clientWidth,h=host.clientHeight,r=Math.min(devicePixelRatio||1,2,1920/Math.max(1,w))
   if(!w||!h)return
   node.width=Math.round(w*r);node.height=Math.round(h*r)
   const g=node.getContext('2d');g.setTransform(r,0,0,r,0,0);draw(g,w,h)
  }
  const ro=new ResizeObserver(update);ro.observe(host);update();attach(()=>ro.disconnect())
 }
 const tone=theme,night=tone==='dark'
 host.dataset.type=f.kind==='day'?'campus':f.kind
 host.dataset.tone=tone
 {
  mountCampusScene({host,id,night,q,on,put,attach,loop,xy,sized,canvas,bg,paused:()=>held})
 }
 host.dataset.rest=String(stopped)
 host.style.setProperty('--held',stopped?'paused':'running')
 host.setAttribute('aria-label',f.title+'。'+f.hint)
 const destroy=()=>{if(dead)return;dead=true;signal.abort();releases.reverse().forEach(fn=>fn());host.replaceChildren()}
 destroy.pause=v=>{if(held===v)return;held=v;if(!v)host.dataset.rest='false';host.style.setProperty('--held',v?'paused':'running');controls.forEach(fn=>fn(v))}
 return destroy
}

const stage=document.querySelector('#effect')
let runtime=null,paused=matchMedia('(prefers-reduced-motion: reduce)').matches
function pause(value=true){
 paused=!!value
 document.documentElement.classList.toggle('paused',paused)
 runtime?.pause(paused)
}
function destroy(){runtime?.();runtime=null}
function start(value=false){
 destroy()
 stage.className='fxStage bigStage'
 pause(value)
 runtime=engine(stage,f.id,paused)
}
window.AISelfFX={pause,resume:()=>pause(false),replay:()=>start(),destroy}
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return
 if(e.key.toLowerCase()==='r')start()
 if(e.key.toLowerCase()==='d')pause(!paused)
})
window.addEventListener('pagehide',e=>{if(!e.persisted)destroy()})
start(paused)
})()
