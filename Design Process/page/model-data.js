// What the 3D model shows about each part, and the build guide's steps.
// Part names match the manifest that Hardware/CAD/block_p.py writes.
// Each part: code, name, job. P codes are printed parts, E codes are bought ones.
// Left and right are as seen from the front of the sign.
const INFO={
  shell_upper:['P1','Upper shell','The top of the sign. It has the screen window and holds the speakers.'],
  shell_lower:['P2','Lower shell','The lower stem and foot. The power cord plugs in through its bottom.'],
  diffuser_upper:['P3','Upper diffuser','The glowing outline. It snaps on over the LED strip and spreads the light.'],
  diffuser_lower:['P4','Lower diffuser','The glowing outline around the lower stem and foot.'],
  cover_upper:['P5','Upper back cover','The back panel. It carries the Pi, converter and USB audio dongle, and hangs on the wall.'],
  cover_lower:['P6','Lower back cover','The back panel for the stem and foot. It holds the DC power jack.'],
  screen_clip_top_left:['P7','Screen clip, top left','Holds a corner of the screen against the shell.'],
  screen_clip_top_right:['P8','Screen clip, top right','Holds a corner of the screen against the shell.'],
  screen_clip_bottom_left:['P9','Screen clip, bottom left','Holds a corner of the screen against the shell.'],
  screen_clip_bottom_right:['P10','Screen clip, bottom right','Holds a corner of the screen against the shell.'],
  speaker_feet:['P11','Speaker feet (4)','Each foot screws under a rear speaker tab, then to the shell, so the speaker cannot move.'],
  speaker_caps:['P12','Speaker caps (4)','Each cap covers the wide hole in a speaker tab, so the small screw can hold it.'],
  stem_splice:['P13','Stem splice','A plate inside the stem. Its screws pull the upper and lower shells tight together.'],
  audio_strap:['P14','USB audio dongle strap','A bar across the USB audio dongle that holds it in its cradle on the back cover.'],
  jack_strap:['P15','DC jack strap','A bar across the power jack. It keeps the jack in place when you plug in or pull out the cord.'],
  pi_bracket_left:['P16','Pi bracket, left','Holds the Pi case to the back cover by its left end.'],
  pi_bracket_low:['P17','Pi bracket, low','Holds the lower right corner of the Pi case to the back cover.'],
  pi_bracket_high:['P18','Pi bracket, high','Holds the upper right corner of the Pi case to the back cover.'],
  'Screen':['E1','Touchscreen','The 8 inch Waveshare screen that shows the videos and controls.'],
  'Screen board':['E2','Screen circuit board','The board on the back of the screen. It comes attached.'],
  'Screen ports':['E3','Screen ports','HDMI for the picture, and two USB-C ports for power and touch.'],
  'Screen ribbon':['E4','Screen ribbon','The flat cable between the screen and its board. It comes attached.'],
  'Screen plugs':['E5','Screen plugs','The ends of the HDMI, power and touch cables.'],
  'Pi case bottom':['E6','Pi case, bottom','Half of the metal case that cools the Raspberry Pi without a fan.'],
  'Pi case top':['E7','Pi case, top','Half of the metal case that cools the Raspberry Pi without a fan.'],
  'Pi board':['E8','Raspberry Pi 4B','The small computer that runs the sign.'],
  'Pi connectors':['E9','Raspberry Pi ports','USB, network, HDMI and power ports, and the pins that send the LED signal.'],
  'Cable plugs':['E11','Raspberry Pi plugs','The ends of the USB, HDMI and power cables.'],
  'Converter':['E12','12V to 5V converter','Turns the 12V from the wall into the 5V that everything inside uses.'],
  'Converter wire 12V':['E12','Converter wire, 12V in','The red wire takes 12V from the DC jack. Check its tag before you connect it.'],
  'Converter wires ground':['E12','Converter wires, ground','The two black wires. The left one goes to the DC jack and the right one to the 5V junction. Check their tags before you connect them.'],
  'Converter wire 5V':['E12','Converter wire, 5V out','The yellow wire sends 5V to the junction. Check its tag before you connect it.'],
  'Converter zip tie':['E23','Converter zip tie','Holds the converter down. It runs under the converter in a groove, through a printed bridge at each end, and over the middle. Use one tie 10 in or longer, or join two or three small ones.'],
  'Bench zip ties':['E24','Wire zip ties','Small ties in the 8 clips on the back covers. Each goes through the slot in its clip and around the wire. Tighten until snug, then trim the end.'],
  'Closing zip ties':['E24','Wire zip ties','Small ties in the 8 clips on the back covers. Each goes through the slot in its clip and around the wire. Tighten until snug, then trim the end.'],
  'USB audio dongle':['E13','USB audio dongle','Turns sound from the Pi into a signal for the speakers.'],
  'Speaker plug':['E14','Speaker plug','Connects both speakers to the USB audio dongle.'],
  'USB cable socket':['E15','USB cable end','The short cable that connects the USB audio dongle to the Pi.'],
  'Level shifter board':['E16','Level shifter board','Raises the Pi LED signal from 3.3V to the 5V the strip needs.'],
  'Level shifter parts':['E17','Level shifter chip and parts','The chip, resistor and capacitor on the level shifter board.'],
  '5V junction':['E18','5V junction','Where the 5V power splits to the Pi, screen, LEDs and level shifter.'],
  'Power jack':['E19','DC power jack','The socket for the 12V power cord, in the bottom of the foot.'],
  'Speaker left':['E20','Left speaker','Plays downward through the slots under the screen section.'],
  'Speaker right':['E21','Right speaker','Plays downward through the slots under the screen section.'],
  'LED strip':['E22','LED strip','The strip behind the glowing outline, in 12 pieces joined at the corners.'],
  'LED chips':['E22','LED strip','The strip behind the glowing outline, in 12 pieces joined at the corners.'],
};

const COLORS={'Screen':0x15161a,'Screen board':0x1f55b8,'Screen ports':0xb9bdc4,'Screen ribbon':0xc9a24a,'Screen plugs':0x34363c,'LED strip':0xf0ece2,'Pi case bottom':0x1d1e22,'Pi case top':0x26272c,'Pi board':0x1f7a4a,'Pi connectors':0xb9bdc4,'Converter':0xb4b7ba,'Converter wire 12V':0xd9342b,'Converter wires ground':0x1b1b1d,'Converter wire 5V':0xf0c020,'Converter zip tie':0xf2f2ee,'Bench zip ties':0xf2f2ee,'Closing zip ties':0xf2f2ee,'USB audio dongle':0x2b2d33,'Speaker plug':0xf0ece0,'USB cable socket':0x34363c,'Level shifter board':0x3f8a4e,'Level shifter parts':0x202226,'5V junction':0xc23b32,'Cable plugs':0x34363c,'Speaker left':0x3a3550,'Speaker right':0x3a3550,'Power jack':0xb0a89a};

const STRIPS=['LED strip','LED chips'];
const COVER_MOUNTED = ['Pi case bottom','Pi case top','Pi board','Pi connectors','Cable plugs','Converter','Converter wire 12V','Converter wires ground','Converter wire 5V','Converter zip tie','Bench zip ties','USB audio dongle','Speaker plug','USB cable socket','Level shifter board','Level shifter parts','5V junction','Closing zip ties'];

function explodeOffset(p){
  const up=p.name.endsWith('upper')?18:p.name.endsWith('lower')?-18:0;
  if(p.name.startsWith('diffuser')) return [0,up,90];
  if(p.name.startsWith('shell')) return [0,up,30];
  if(p.name.startsWith('cover')) return [0,up,-150];
  if(p.name.startsWith('screen_clip')) return [0,0,-40];
  if(p.name==='stem_splice') return [0,0,-20];
  if(p.name==='audio_strap'||p.name==='jack_strap') return [0,0,-60];
  if(p.name.startsWith('pi_bracket')) return [0,0,-70];
  if(p.name.startsWith('Screen')) return [0,0,-14];
  if(STRIPS.includes(p.name)) return [0,0,55];
  if(p.name.startsWith('Speaker ')||p.name==='speaker_feet'||p.name==='speaker_caps') return [0,-8,-60];
  if(p.name==='Power jack') return [0,0,-60];
  if(COVER_MOUNTED.includes(p.name)) return [0,0,-100];
  return [0,0,0];
}

const BACK=[.12,.1,-1], FRONT=[.25,.12,1];
// Parts that ride on the back cover, and the wires that stay with it.
const hold=['cover_upper','pi_bracket_left','pi_bracket_low','pi_bracket_high','audio_strap','Pi case bottom','Pi case top','Pi board','Pi connectors','Cable plugs','Converter','Converter wire 12V','Converter wires ground','Converter wire 5V','Converter zip tie','Bench zip ties','USB audio dongle','Speaker plug','USB cable socket','Level shifter board','Level shifter parts','5V junction'];
const inner=['5V converter to junction','5V to Pi','5V to level shifter','Pi GPIO to shifter','USB to dongle'];
const STEPS=[
  {title:'Join the two shell sections',text:'Lay both shell sections face down on a soft cloth. Slide the lips on the lower section in behind the upper one, until the wedge drops into its notch and the seam closes. Start all 4 M3 × 10 mm screws in the splice, then tighten them a little at a time.',
   add:['shell_upper','shell_lower','stem_splice'],from:{stem_splice:[0,0,-90]},dir:BACK,dist:1.0,
   tips:['The holes in the splice sit slightly closer together than the posts, so the screws pull the seam shut.','Glue the joint too if you want it stronger.']},
  {title:'Stick on the LED strip',text:'Turn the shell face up. Cut the strip into 12 sections, only at its cut marks, and stick them to the channel wall with the arrows all pointing the same way. Solder 3 jumpers across each of the 11 corners: 26 AWG, and 28 AWG at the tight corner under the top-left notch.',
   add:['LED strip','LED chips'],from:{'LED strip':[0,0,70],'LED chips':[0,0,70]},wires:['LED corners'],dir:FRONT,dist:1.0,
   tips:['Solder long leads to both strip ends and feed them through the two holes at the inside corner by the stem.','Push each piece down until its edge rests on the channel floor. That sets the height for you.','Test the strip now, before the diffuser goes on. A bad joint is easiest to fix while the channel is open.']},
  {title:'Snap on the diffusers',text:'Start with the lower section. Set it over the LED channel so its T-shaped keys drop into the slots in the shell, then press down with your thumbs, starting at a corner and working around. Each bead clicks into its pocket. Then do the upper section the same way. Its sloped ends cover the slopes on the lower one. No glue is needed.',
   tips:['Every end at the stem seam has a bead 12 mm from it. Press there last, until both ends click.','Take the upper section off first. Put a flat screwdriver in the slot under the screen section and twist gently, then work around, lifting as each bead lets go. The lower section has its slot under the foot.'],
   add:['diffuser_upper','diffuser_lower'],from:{diffuser_upper:[0,0,140],diffuser_lower:[0,0,70]},dir:FRONT,dist:1.0},
  {title:'Fit the speakers',text:'Turn the shell face down again. On the bench, screw a foot under both rear tabs of each speaker, with a cap over the wide hole. The slotted end of the foot points the way the drivers face. Slide each speaker in from the back, drivers facing the grille and front tabs under the pads. Then screw each foot to the end of the rib under the speaker. That takes 8 M3 × 10 mm screws in all.',
   add:['Speaker left','Speaker right','speaker_feet','speaker_caps'],from:{'Speaker left':[0,0,-90],'Speaker right':[0,0,-90],speaker_feet:[0,0,-90],speaker_caps:[0,0,-90]},dir:[.1,.75,-1],dist:.72,focus:[196,186,0],
   tips:['All 4 of the last screws go in straight from the back.','Before tightening them, press each speaker down so it rests flat on its ribs. The slots allow for small size differences.','If a speaker buzzes, stick a thin strip of foam tape between its front tabs and the pads.']},
  {title:'Fit the screen',text:'Set the screen in from the back, rotated 180° so its ports face down. Screw on the 4 corner clips with M3 × 10 mm screws.',
   add:['Screen','Screen board','Screen ports','Screen ribbon','screen_clip_top_left','screen_clip_top_right','screen_clip_bottom_left','screen_clip_bottom_right'],
   from:{Screen:[0,0,-90],'Screen board':[0,0,-90],'Screen ports':[0,0,-90],'Screen ribbon':[0,0,-90],screen_clip_top_left:[0,0,-50],screen_clip_top_right:[0,0,-50],screen_clip_bottom_left:[0,0,-50],screen_clip_bottom_right:[0,0,-50]},dir:BACK,dist:1.0,
   tips:['Tighten by hand until snug. Every screw threads straight into the plastic.']},
  {title:'Plug the cables into the screen',text:'Plug in the HDMI ribbon (straight plugs at both ends), the USB-C power lead and the side-angle USB-C end of the touch cable. Leave their other ends loose for now.',
   add:['Screen plugs'],from:{'Screen plugs':[0,-45,0]},dir:BACK,dist:.8,focus:[171,270,0],
   tips:['The screen ports get covered later, so this is the only time they are easy to reach.','The back view shows the screen upside down. That is correct.']},
  {title:'Build up the back cover on your bench',text:'With the cover on the bench, mount the Pi in its case, the converter, the 5V junction, the level shifter and the USB dongle. Wire everything that stays on the cover.',
   add:hold,hold:true,only:true,from:Object.fromEntries(hold.map(n=>[n,[0,0,110]])),wires:inner,dir:[.2,.15,1],dist:.75,focus:[191,265,-170],
   tips:['The three brackets rest on top of the Pi case and screw to the posts beside it. Use the larger holes. Brackets printed before January 2, 2027 have a second, smaller hole that stays empty.','Lay the converter in its corner stops with its flat side down and its wires facing the stem. One zip tie holds it: pass it under both printed bridges and the converter, in the groove, then up over the middle between two low fins.','The converter\'s own wires use other colors: red is 12V in and yellow is 5V out. Go by the tags on them.','The USB dongle has no mounting holes. Set it in its cradle and screw the strap over it.','Route the wires through the clips and zip-tie them.','Fit the microSD card before the Pi goes in its case, or check that you can still reach its slot.','Finish every solder joint and tie down these wires now.']},
  {title:'Connect the cover to the shell',text:'Stand the cover on its long bottom edge right behind the shell, close enough for the shortest cables to reach. Connect the cables between the two halves.',
   add:[],hold:true,dir:[1,.3,.1],dist:1.25,focus:[166,226,-60],
   tips:['1. HDMI ribbon into the Pi. Connect this first, because it is the shortest.','2. Screen power and the touch cable (straight USB-A end into the Pi).','3. Speaker plug into the dongle.','4. LED 5V at both ends and LED data. The 12V leads from the jack connect at the last step, when the lower cover goes on.','The model shows solid parts, so it cannot show how the loose cables flex here. Try this step on the bench before printing the full sign.']},
  {title:'Test it with the cover open',text:'Power it up before closing anything. Check the video, sound, touch and LEDs, then run vcgencmd get_throttled to confirm there are no low-voltage warnings.',
   add:[],hold:true,dir:[1,.3,.1],dist:1.25,focus:[166,226,-60]},
  {title:'Fold the cover closed',text:'Unplug the power. Fold the cover closed, guiding the loose wires into the channels behind the screen and above the speakers. Then set the DC jack in its pocket on the lower cover, opening facing down, and screw its strap over it with 2 M3 × 10 mm screws. Connect the 12V leads to its screw terminals, + to + and − to −, then fit the lower cover and all the cover screws. The power cord plugs in through the hole in the bottom of the foot.',
   add:['cover_lower','Power jack','jack_strap','Closing zip ties'],from:{'Closing zip ties':[0,0,-170],...Object.fromEntries(hold.map(n=>[n,[0,0,-170]])),cover_lower:[0,0,-170],'Power jack':[0,0,-170],jack_strap:[0,0,-200]},wires:['*'],dir:BACK,dist:1.0,
   tips:['The wires appear here in their final positions.','Do not force the cover. If it will not seat, a wire is in the way.','The upper cover bridges the joint between the shells, which makes the sign stronger.','Pushing the plug in presses the jack into the stops at its terminal end. The strap holds it when you pull the plug out, and two small ridges in front of its square body stop it if it slips.']},
  {title:'Hang it on the wall',text:'Stick on the 4 rubber bumpers, set 2 wall screws 196 mm apart, and hang the sign on its keyholes. Plug in the power cord at the foot.',
   add:[],wires:['*'],dir:FRONT,dist:1.0},
];
