// Lists the page shows outside the 3D model. Edit these when a print, a purchase or a size changes.

const FACTS=[
  ['Sign','14.8 × 12.4 × 2.2 in'],['Picture','6.8 × 4.3 in, 1280 × 800'],
  ['Outline','200 LEDs, 1.3 m of strip'],['Sound','Two speakers, firing down'],
  ['Power','One 12V cord into the foot'],['Printer','Bambu H2C, two main sections'],
];

// Printed parts. when: now, check (one quick test first), maybe (a cheap gamble) or wait.
// done: ticked until John changes it. codes match INFO in model-data.js.
const PRINTS=[
  {file:'BLACK_shell_lower_A',codes:['P2'],size:'118 × 139 × 55',when:'now',note:"Smooth plate, with supports under the ledge and the channel floor. If the cord's plug doesn't fit the hole in the foot, open it up with a drill or file."},
  {file:'BLACK_shell_upper_A',codes:['P1'],size:'315 × 238 × 55',when:'check',need:'A printed foot drops into a corner of a speaker without force',note:'The speakers fit the CAD at the length you measured. Left nozzle only. Smooth plate, same supports as the lower shell.'},
  {file:'WHITE_diffuser_lower_A',codes:['P4'],size:'118 × 139 × 15',when:'check',need:'The white test corner glows evenly with the strip lit behind it',note:'No supports. The strip runs on 5V. Never connect it to the 12V adapter.'},
  {file:'WHITE_diffuser_upper_A',codes:['P3'],size:'315 × 238 × 15',when:'check',need:'The lower diffuser snaps on well',note:'Left nozzle only. No supports.'},
  {file:'BLACK_pi_bracket_left_A',codes:['P16'],size:'3 mm thick',when:'maybe',note:'Prints again if the Pi case turns out bigger than the estimate.'},
  {file:'BLACK_pi_bracket_low_A',codes:['P17'],size:'3 mm thick',when:'maybe'},
  {file:'BLACK_pi_bracket_high_A',codes:['P18'],size:'3 mm thick',when:'maybe'},
  {file:'BLACK_cover_upper_A',codes:['P5'],size:'309 × 261 × 24',when:'wait',need:'Measure the dongle, converter and Pi case',note:'Left nozzle only.'},
  {file:'BLACK_cover_lower_A',codes:['P6'],size:'111 × 109 × 15',when:'wait',need:'Measure the DC jack and plug'},
  {file:'BLACK_audio_strap_A',codes:['P14'],size:'45 × 12 × 3',when:'wait',need:'Measure the USB audio dongle'},
  {file:'BLACK_jack_strap_A',codes:['P15'],size:'38 × 12 × 3',when:'wait',need:'Measure the DC jack and plug'},
  {file:'BLACK_speaker_mounts_A',name:'Speaker mounts',codes:['P11','P12'],parts:['speaker_feet','speaker_caps'],size:'50 × 24 × 18',when:'now',done:true,note:'4 feet and 4 caps in one file. The caps fit screw holes 91 to 93 mm apart. If yours are nearer 90, snip or sand off the short peg under each cap.'},
  {file:'BLACK_screen_clip_top_left_A',codes:['P7'],size:'33 × 22 × 8',when:'now',done:true,note:'Older 33 × 16 mm clips are too short.'},
  {file:'BLACK_screen_clip_top_right_A',codes:['P8'],size:'33 × 22 × 8',when:'now',done:true},
  {file:'BLACK_screen_clip_bottom_left_A',codes:['P9'],size:'33 × 22 × 8',when:'now',done:true},
  {file:'BLACK_screen_clip_bottom_right_A',codes:['P10'],size:'33 × 22 × 8',when:'now',done:true},
  {file:'BLACK_stem_splice_A',codes:['P13'],size:'25 × 40 × 4',when:'now',done:true,note:'Joins the two shells.'},
];
const WHEN={
  now:['Print now','Nothing left to check.'],check:['After a quick check','Print each one once its check passes.'],
  maybe:['Optional','About 4 g in all, so a cheap gamble until the Pi case is measured.'],
  wait:['Wait','Each one needs a measurement first.'],done:['Printed','Untick one to print it again.'],
};

const MEASURE=[
  ['DC jack and cord plug','Body length, width and height of the jack, and the width of the plastic around the plug. The CAD guesses 30 × 14 × 11.5 mm for the jack, and the foot hole is 11 mm.',['P6','P15']],
  ['USB audio dongle','Total length, body length, width and thickness.',['P5','P14']],
  ['Pi in its case','Length, width, thickness, and height to the top of the USB ports.',['P5','P16','P17','P18']],
  ['Converter','That it fits a 66 × 60 × 22 mm pocket, and which side its wires leave.',['P5']],
  ['LED strip','Spacing of the cut marks, total length and thickness. This sets the LED count and changes no printed part.',[]],
  ['Screen','Exact port positions on the rear board. The CAD has them from photos, within about 1 mm.',[]],
  ['Speakers','Just shy of 100 mm long, with screw holes about 90 to 92 mm apart. The shell and feet fit either way. Still useful: which end the cable leaves.',['P1'],true],
];

const az=id=>'https://www.amazon.com/dp/'+id, search=q=>'https://www.amazon.com/s?k='+q;
// Things to buy. show: a part name in the 3D model. have: ticked until John changes it.
const BUY=[
  {group:'Electronics',items:[
    {id:'screen',name:'Waveshare 8DP-CAPLCD 8" screen',url:az('B0BPMCTQQ8'),spec:'1280 × 800 HDMI, touch',qty:'1',why:'Comes with HDMI, USB, a micro-HDMI adapter and spacers. Tested on the Pi.',show:'Screen',have:true},
    {id:'strip',name:'FCOB WS2812B strip, 6.56 ft',url:az('B0FL7GKGVM'),spec:'5V, 160 LEDs/m, 5 mm wide',qty:'1.3 m',why:'The glowing outline: 200 LEDs in 12 sections. Check its cut marks. If they come every 2 LEDs, the layout becomes 192.',show:'LED strip',have:true},
    {id:'adapter',name:'Meiyue 12V 5A adapter',url:az('B0BPSQ84TT'),spec:'60W, 5.5 × 2.1 mm plug',qty:'1',why:'The only cord into the sign, about 5 ft long. Check that it is center positive.'},
    {id:'jack',name:'Female DC jack with screw terminal',spec:'5.5 × 2.1 mm, 2-way',qty:'1',why:'Often included with the adapter. Buy a pack if yours was not. It sits under a printed strap in the foot.',show:'Power jack'},
    {id:'converter',name:'uxcell 12V to 5V converter',url:az('B01ENT1PPM'),spec:'10A 50W, potted, 64 × 57 × 22 mm',qty:'1',why:'Turns 12V into a steady 5V beside the parts that use it. Any potted 5V 10A module up to 66 × 60 × 22 mm fits.',also:[['Aweking',az('B06WWBDW31')],['YAXIGE (add a foam pad)',az('B0G2S9VRZQ')],['DROK',az('B00CEP3A0Q')]],show:'Converter'},
    {id:'shifter',name:'SN74AHCT125N, 5 pack',url:az('B08FHD994N'),spec:'3.3V to 5V logic',qty:'1',why:'Raises the Pi data signal to the 5V the strip expects. The rest are spares.',show:'Level shifter parts'},
    {id:'perfboard',name:'PATIKIL perfboard, 24 pack',url:az('B0CBPRBRTT'),spec:'1.2 × 1.2 in',qty:'1',why:'Holds the level shifter circuit.',show:'Level shifter board'},
    {id:'case',name:'Geekworm N300 heatsink case',url:az('B07X5Y81C6'),spec:'16 mm thick, for Pi 4',qty:'1',why:'Cools the Pi with no fan inside the closed sign.',show:'Pi case top'},
  ]},
  {group:'Cables',items:[
    {id:'pigtail',name:'Vovucai USB-C power leads, 5 pack',url:az('B0F31YX6XX'),spec:'22 AWG, 5V 3A',qty:'2',why:'One powers the Pi and one powers the screen, straight from the 5V junction. Cut to about 30 cm.'},
    {id:'hdmi',name:'chenyang flat HDMI to micro-HDMI cable',url:az('B01367WEI4'),spec:'0.2 m, straight plugs at both ends',qty:'1',why:'The CAD uses straight plugs. If the listing offers angled ones, pick straight.',also:[['Similar ribbon kits',search('FPC+flat+HDMI+ribbon+kit+straight+micro+HDMI+20cm')]],show:'Screen plugs'},
    {id:'touch',name:'Touch cable',url:search('USB+A+to+USB+C+left+right+angle+90+degree+1ft+data+cable'),spec:'Straight USB-A to 90° side-angle USB-C, about 1 ft',qty:'1',why:'Carries touch to the Pi, so it must carry data. The route is 259 mm between plugs, so 6 in is too short.',show:'Screen plugs'},
  ]},
  {group:'Filament and hardware',items:[
    {id:'white',name:'eSUN Lithophane White PLA+, 1 kg',url:az('B0D7PZS1VV'),spec:'Translucent white',qty:'2 prints',why:'The two diffusers that blend the LEDs into one line.',show:'diffuser_upper'},
    {id:'screws',name:'Glvaner M3 × 10 mm self-tapping screws',url:az('B09NPL4P9W'),spec:'Stainless, pan washer head, 100 pack',qty:'50',why:'The only screw size in the sign.'},
    {id:'bumpers',name:'Stick-on rubber bumpers',url:search('rubber+bumper+feet+8mm+tall+adhesive'),spec:'About 8 mm tall',qty:'4',why:'Hold the back off the wall so the vents can breathe.'},
    {id:'wire',name:'26 and 28 AWG stranded wire',url:search('28+AWG+stranded+silicone+wire'),spec:'Short lengths',qty:'33 jumpers',why:'3 at each of 11 corners. 26 AWG carries the strip power, and 28 AWG fits the tight corner under the top-left notch.',show:'wire:LED corners'},
    {id:'wire22',name:'22 AWG wire, red and black',spec:'Short lengths',qty:'1 pair',why:'5V and ground from the junction to the level shifter.',show:'wire:5V to level shifter'},
    {id:'cap',name:'0.1 µF ceramic capacitor',url:search('0.1uF+ceramic+capacitor+through+hole'),spec:'Through-hole',qty:'1',why:'Steadies the level shifter power.',show:'Level shifter parts'},
    {id:'ties',name:'Small zip ties',spec:'3.6 mm wide or narrower',qty:'10',why:'For the wire clips on the back cover.'},
    {id:'wall',name:'Wall screws',spec:'Heads under 9 mm, shafts under 5 mm',qty:'2',why:'For the keyholes, 196 mm apart.'},
    {id:'foam',name:'Thin foam tape',spec:'',qty:'',why:'Goes under the USB dongle strap. The diffusers snap on, so there is no glue to buy.'},
  ]},
  {group:'Optional',items:[
    {id:'fuse',name:'YUNPICAR fuse holders, 2 pack',url:az('B09539L14T'),spec:'18 AWG, with 5A mini blade fuses',qty:'1',why:'Recommended. Protects the LED wires if something shorts.'},
    {id:'extension',name:'Fancasee DC extension cord',url:az('B09SZ88S1Y'),spec:'6 ft, 18 AWG, 5.5 × 2.1 mm',qty:'1',why:'Only if the 5 ft cord falls short. Check that it is rated for 3A or more.'},
    {id:'panel',name:'Panel-mount barrel jack',url:az('B0DP6MNQQB'),spec:'5.5 × 2.1 mm',qty:'1',why:'Only for a flush socket in the foot. The foot hole in the CAD would have to change.'},
  ]},
];
const OWNED='Raspberry Pi 4B, microSD card, USB audio dongle and its short cable, both speakers, 18, 20 and 24 AWG wire, heat shrink, the 330Ω resistor, the 1000 µF capacitor, multimeter, black filament and soldering gear.';

const POWER=[['Raspberry Pi 4B',2.0,'Planning allowance'],['LEDs, gold',2.0,'About 1.3 m at full gold, capped in software'],['Screen',0.8,"Maker's rating"],['Audio at peak',0.5,'Estimate for your speakers']];
const BRINGUP=[
  'Check that the adapter is center positive, then wire its DC jack to the converter input.',
  'Measure the converter output with nothing else connected. Expect about 5.0 to 5.25V.',
  "Solder the 5V junction and the Pi's USB-C lead, then boot the Pi.",
  "Add the screen's USB-C lead, then its HDMI ribbon and touch cable.",
  'Play a video and run vcgencmd get_throttled. A result of 0x0 means no low-voltage events.',
  'Build the level shifter board. Power it from the junction and measure 5V between pins 14 and 7 before connecting the Pi.',
  "Add the strip's power at both ends and the 1000 µF capacitor, then the data wire. Test at low brightness first.",
  'Run everything together for a few hours before it goes in the enclosure.',
];
