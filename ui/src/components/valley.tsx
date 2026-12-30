// Original layered vector landscape. All positions are deterministic across SSR and hydration.
function noise(i:number){return Math.abs((Math.sin(i*13.1721+7.1)*117.89)%1)}
function forest(n:number,base:number,tilt:number,scale:number){
 return Array.from({length:n},(_,i)=>{
  const x=1280*(i+noise(i*2))/n, y=base-tilt*Math.pow(x/1280,5)+noise(i)*6
  return <use key={i} href="#fir" transform={'translate('+x+' '+Math.round(y)+') scale('+(scale*(.2+.8*noise(i*7))).toFixed(2)+')'}/>
 })
}
export function Valley(){
 return <svg className="valley" aria-hidden viewBox="0 0 1240 740" preserveAspectRatio="xMidYMid slice">
 <defs>
  <linearGradient id="sky" x2="0" y2="1"><stop stopColor="#aed1c8"/><stop offset=".31" stopColor="#fbdfb3"/><stop offset=".58" stopColor="#ffc690"/><stop offset="1" stopColor="#fff3cb"/></linearGradient>
  <linearGradient id="water" x2=".12" y2="1"><stop stopColor="#ffdeab"/><stop offset=".45" stopColor="#abc9b7"/><stop offset="1" stopColor="#4c8980"/></linearGradient>
  <linearGradient id="mist" x2="0" y2="1"><stop stopColor="#44827b"/><stop offset="1" stopColor="#afc3a3"/></linearGradient>
  <filter id="paper"><feTurbulence type="fractalNoise" baseFrequency=".56" numOctaves="3" stitchTiles="stitch"/></filter>
  <path id="fir" d="M-1 4L-1 -15L-19 -9L-13 -16L-21 -14L-8 -29L-17 -25L-8 -40L-15 -36L-5 -52L-12 -48L-4 -64L-8 -60L-2 -77L-5 -73L0 -100L6 -73L3 -75L10 -58L5 -63L12 -47L7 -50L15 -34L9 -38L18 -24L9 -28L20 -13L13 -15L17 -8L1 -15L2 4Z"/>
  <path id="swift" d="M-22 -8Q-9 -8 0 0Q7 -10 23 -12Q7 -7 0 4Q-7 -3 -22 -8"/>
 </defs>
 <path fill="url(#sky)" d="M0 0H1240V740H0Z"/>
 <circle cx="771" cy="233" r="148" fill="#fff1af" opacity=".24"/>
 <circle cx="771" cy="233" r="115" fill="#fff6c9"/>
 <g fill="#fff6dc" opacity=".61">
 <path d="M399 158q89 -9 138 -13q43 -21 90 -5q47 3 97 10l-116 4zM873 91q86 -10 113 -18q23 -10 49 -2l129 9zM822 206l157 -15 88 5zM312 222l188 -14 85 6z"/>
 </g>
 <path fill="#d3ae87" d="M0 286L461 259L523 223L559 232L587 219L650 263L719 283L769 275L820 245L847 251L924 195L965 215L1050 191L1240 230V475H0"/>
 <path fill="#a8b3a0" d="M0 328L272 197L409 263L520 281L576 309L648 296L740 333L859 283L912 280L1030 209L1087 231L1240 126V440H0"/>
 <path fill="url(#mist)" d="M0 349L241 244Q380 236 487 327L673 371L814 354L967 309L1080 242L1240 223V466H0"/>
 <g fill="#52897c">{forest(260,409,145,.42)}
 <path d="M0 397H803L965 374L1122 334L1240 249V466H0"/></g>
 <path fill="url(#water)" d="M0 424H1240V740H0Z"/>
 <path fill="#397469" d="M0 202Q226 228 381 345L585 411L788 438L0 466Z"/>
 <g fill="#fff4c6">{Array.from({length:60},(_,i)=><rect key={i} x={Math.round(770+Math.sin(i*29)*i*1.6)} y={429+i*5} width={Math.round(noise(i)*106+6)} height={i%4===1?3:1} opacity=".72"/>)}</g>
 <g fill="#285f54">{forest(305,516,206,.67)}
 <path d="M0 492L595 505L746 493L1010 440L1130 388L1240 324V553L988 533L825 530L735 521H0"/></g>
 <path fill="#327366" d="M0 340Q196 339 320 440Q387 493 642 536L0 626Z"/>
 <g fill="#174c42">{forest(218,660,296,1.32)}
 <path d="M0 629Q426 535 741 630Q1046 588 1240 358V740H0"/></g>
 <g fill="#103b34">
 <use href="#fir" transform="translate(1175 605) scale(4.6)"/><use href="#fir" transform="translate(1080 614) scale(3.4)"/>
 <use href="#fir" transform="translate(1220 651) scale(4)"/><use href="#fir" transform="translate(1013 704) scale(2.9)"/>
 <path d="M0 552Q374 504 610 677Q893 779 1240 503V740H0Z"/></g>
 <g fill="#284d42"><use href="#swift" transform="translate(582 152) rotate(-14) scale(.82)"/><use href="#swift" transform="translate(632 117) rotate(9) scale(.58)"/><use href="#swift" transform="translate(541 111) rotate(17) scale(.4)"/></g>
 <path filter="url(#paper)" opacity=".23" style={{mixBlendMode:"multiply"}} d="M0 0H1240V740H0Z"/>
 </svg>
}
