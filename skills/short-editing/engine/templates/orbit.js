// Six-second vertical launch card. Copy star.png and glyph/rocket.png from assets/icons into the project's matching paths.
window.SPEC = {
  title: 'Ready for launch', silent: true, duration: 6, layout: {keys:[[0,1920]]},
  music: {bed:'enquete',offset:24}, mix:{music:-18,sfx:-24},
  scenes: [{type:'board',from:0,to:6,pre:.4,items:[
    {k:'text',text:'MISSION  01',size:56,color:'blue',at:0,x:540,y:330},
    {k:'img',img:'assets/icons/glyph/rocket.png',s:450,h:450,at:.24,x:540,y:795,posKeys:[[.24,[460,910]],[4.95,[585,725]],[5.84,[1200,-120]]]},
    {k:'img',img:'assets/icons/star.png',s:100,h:100,at:.65,x:225,y:605},
    {k:'img',img:'assets/icons/star.png',s:75,h:75,at:.88,x:835,y:915},
    {k:'text',text:'Ready for',size:112,at:1.1,x:540,y:1260},
    {k:'text',text:'launch.',size:158,color:'blue',at:1.45,x:540,y:1420}
  ]}]
};
