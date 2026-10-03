// Offline SDK contract checks; live provider authentication is checked separately.
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const html = fs.readFileSync('assets/map/live_map.html', 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
for (const provider of ['osm', 'amap', 'baidu']) {
  let marker, map, frame;
  const elements = {};
  const element = id => elements[id] ||= {style:{}, clientWidth:800, clientHeight:600};
  class Point { constructor(lng,lat){this.lng=lng;this.lat=lat;} }
  class MapStub {
    constructor(){map=this;this.moves=0;}
    invalidateSize(){} setView(){return this;} on(){} addEventListener(){} add(){} addOverlay(){}
    centerAndZoom(){} enableScrollWheelZoom(){} setCenter(){this.moves++;} panTo(){this.moves++;}
    latLngToContainerPoint(){return {x:400,y:300};} pointToPixel(){return {x:400,y:300};}
    lngLatToContainer(){return {getX:()=>400,getY:()=>300};}
  }
  class Marker {
    constructor(options){marker=this;this.setPosition(options.position||options);}
    setPosition(p){this.p=Array.isArray(p)?new Point(p[0],p[1]):p;}
    setLatLng(p){this.p=new Point(p[1],p[0]);}
    getPosition(){return this.p;} getLatLng(){return this.p;} addTo(){return this;}
  }
  class Line {setPath(p){this.path=p;}setLatLngs(p){this.path=p;}addTo(){return this;}}
  const context={ResizeObserver:class {observe(){}},console,performance:{now:()=>0},requestAnimationFrame:f=>{frame=f;return 1;},cancelAnimationFrame:()=>{frame=null;},setTimeout:()=>{},
    document:{getElementById:element,createElement:()=>({}),head:{appendChild:()=>{}}},
    L:{map:()=>new MapStub(),marker:p=>{const m=new Marker(p);m.setLatLng(p);return m;},divIcon:()=>({}),polyline:()=>new Line(),tileLayer:()=>({addTo(){return this;},on(){}})},
    AMap:{Map:MapStub,Marker,Pixel:Point,Polyline:Line},BMap:{Map:MapStub,Marker,Point,Polyline:Line}};
  context.window=context;
  vm.createContext(context); vm.runInContext(script,context);
  const sample={lat:30,lng:120,gcjLat:30.1,gcjLng:120.1,bdLat:30.2,bdLng:120.2,preview:true};
  context.updatePosition(sample); // retain latest while provider is loading
  context.initializeMap({provider,key:'test',security:'test'});
  if(provider==='amap')context.amapReady();if(provider==='baidu')context.baiduReady();
  const expected=provider==='osm'?[120,30]:provider==='amap'?[120.1,30.1]:[120.2,30.2];
  assert.equal(marker.p.lng,expected[0]);assert.equal(marker.p.lat,expected[1]);
  context.updatePosition({...sample,lat:31,gcjLat:31.1,bdLat:31.2,preview:false});
  frame(200);assert.equal(marker.p.lat,expected[1]+1);
  assert.equal(map.moves,1,'on-screen updates must not pan or recreate the map');
  element('follow').onclick();assert.equal(element('follow').textContent,'跟随位置：关');
  element('follow').onclick();assert.equal(map.moves,2);
  console.log(provider+': position, pending update, animation and follow checks passed');
}
