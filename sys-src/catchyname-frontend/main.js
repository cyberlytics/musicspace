import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
//import { texture } from 'three/src/nodes/accessors/TextureNode.js';


const scene = new THREE.Scene();
const renderer = new THREE.WebGLRenderer();
renderer.setSize( window.innerWidth, window.innerHeight );
document.body.appendChild( renderer.domElement );

const camera = new THREE.OrthographicCamera(  window.innerWidth/ - 2,  window.innerWidth / 2, window.innerHeight / 2, window.innerHeight / - 2, 0.1, 100 );

//camera.position.set( 0, 0, 100 );
camera.zoom = 300; 
camera.updateProjectionMatrix();
scene.add( camera );

const raycaster = new THREE.Raycaster();
const mouse = new THREE.Vector2();



const MAX_SONGS = 40000; 
const geometry = new THREE.PlaneGeometry(2,2 );

const outlineMaterial = new THREE.MeshBasicMaterial({color: 0x633333, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1});
const outlineMesh = new THREE.InstancedMesh(geometry, outlineMaterial, MAX_SONGS);
outlineMesh.count = 0;
outlineMesh.frustumCulled = false;
scene.add(outlineMesh);

const material = new THREE.MeshBasicMaterial({ color:  0x00ffcc, side: THREE.DoubleSide});
const instancedMesh = new THREE.InstancedMesh(geometry, material, MAX_SONGS);
instancedMesh.count = 0;
instancedMesh.frustumCulled = false;
scene.add( instancedMesh );


const temp = new THREE.Object3D();
//const temp1 = new THREE.Object3D();

let visible = 0;
let reload = null;
let latRequID = 0;

let lastSquare = null;
let lastZoom = null;
let arrSongs = [];

const controls = new OrbitControls( camera, renderer.domElement );
controls.enableRotate = false;

controls.mouseButtons = {
  LEFT: THREE.MOUSE.PAN,
  MIDDLE: THREE.MOUSE.DOLLY, // Mausrad zoomt
  RIGHT: THREE.MOUSE.PAN     // verschiebt Karte
};
controls.update();

const tooltip = document.getElementById('song-tooltip');
const tooltipTitle = document.getElementById('tooltip-title');
const tooltipArtist = document.getElementById('tooltip-artist');



async function updateSongsIfNeeded(){

  const bounds = getBounds(camera);
  const padded = addPadding(bounds,100);
  const square = boundsToSquare(padded);
  
  if (!enoughChanged(square, lastSquare, 50)){
    return null;
  }

  lastSquare = square;

  //return renderSongs(arrSongs);
  return await loadSongs();

}

async function loadSongs(){

  const bounds = getBounds(camera);
  const padded = addPadding(bounds,100);
  const square = boundsToSquare(padded);
  

  const response = await fetch(`http://localhost:8000/api/titles/${square.x}/${square.y}?size=${square.size}`);
  

  if (!response.ok) {
    throw new Error(`HTTP Fehler: ${response.status}`);
  }
  //console.log("Response:", response);

  const data = await response.json();

  //console.log("Data:", data);
  //const response = await fetch(`/api/titles/${minX}/${minY}?size=${size}`);
  //const data = await response.json();

  return data;
}

function centerCamera(songs){

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  const maxCount = Math.min(songs.length, MAX_SONGS);

  for (let i=0; i < maxCount; i++){
    if (songs[i].x_coord < minX) minX = songs[i].x_coord;
    if (songs[i].x_coord > maxX) maxX = songs[i].x_coord;
    if (songs[i].y_coord < minY) minY = songs[i].y_coord;
    if (songs[i].y_coord > maxY) maxY = songs[i].y_coord;

  }

  const centerX = (minX+maxX) / 2;
  const centerY = (minY+maxY) / 2;

  camera.position.set(centerX,centerY,10);
  camera.updateProjectionMatrix();
  controls.target.set(centerX,centerY,0);
  controls.update();

}

function getBounds(camera){
  const currentZoom = camera.zoom;
  const minX = camera.position.x + (camera.left / currentZoom);
  const minY = camera.position.y + (camera.bottom / currentZoom);
  const maxX = camera.position.x + (camera.right / currentZoom);
  const maxY = camera.position.y + (camera.top / currentZoom);
  //const size = maxX - minX;
  
  return {minX,minY,maxX,maxY};
}

function addPadding(bounds, padding = 100){
  return {
    minX: bounds.minX - padding,
    minY: bounds.minY - padding,
    maxX: bounds.maxX + padding,
    maxY: bounds.maxY + padding,
  };
}

function enoughChanged(nextSquare, prevSquare, tolerance = 50){
  if (!prevSquare) return true;

  return (Math.abs(nextSquare.x - prevSquare.x) > tolerance || Math.abs(nextSquare.y - prevSquare.y) > tolerance || Math.abs(nextSquare.size - prevSquare.size) > tolerance);
}

function boundsToSquare(bounds){
  const size= Math.max(bounds.maxX - bounds.minX, bounds.maxY - bounds.minY);

  return{x: bounds.minX,y: bounds.minY, size};
}

function adaptSizeSong(song, zoom){
  
  const final = (song.popularity/100) * 15 + 7;
  const size = final / (2*zoom);
  return size;
}

function renderSongs(){
  let songs = arrSongs;
  const maxCount = Math.min(songs.length, MAX_SONGS);
  instancedMesh.count = maxCount;
  outlineMesh.count = maxCount;
  const requPop = 500 / camera.zoom;

  //song title and artist popup
  //const song1 = songs[0];
  //tooltipTitle.textContent = song1.track_name;
  //tooltipArtist.textContent = song1.artist_name;
  //tooltip.setAttribute('aria-hidden','false');

  for (let i = 0; i < maxCount; i++) {
    const song = songs[i];

    if (song.popularity < requPop){
      temp.position.set(song.x_coord, song.y_coord, 0);
      temp.scale.set(0,0,0);
      temp.updateMatrix();
      instancedMesh.setMatrixAt(i, temp.matrix);
      outlineMesh.setMatrixAt(i, temp.matrix);
    }
    else if (song.popularity >= requPop){
      const size = adaptSizeSong(song, camera.zoom);
      const z = (song.popularity / 100)  + 0.5;

      //outline mesh dahinter
      temp.position.set(song.x_coord, song.y_coord, z -0.01);
      temp.scale.set(size * 1.15, size * 1.15, 1);
      temp.updateMatrix(); 
      outlineMesh.setMatrixAt(i, temp.matrix);

      //instanceMesh leicht davor
      temp.position.set(song.x_coord, song.y_coord, z);
      temp.scale.set(size, size, 1);
      temp.updateMatrix();
      instancedMesh.setMatrixAt(i, temp.matrix);

      
    }
  }
  outlineMesh.instanceMatrix.needsUpdate = true;
  instancedMesh.instanceMatrix.needsUpdate = true;
}


async function init() {
  try{
    arrSongs = await loadSongs();
    console.log(arrSongs.length);
    centerCamera(arrSongs);
    renderSongs(); 
    renderer.setAnimationLoop(animate);

  }catch (error) {
    console.error("Fehler in init:", error);
    renderer.setAnimationLoop(animate);
  }
  
}

window.addEventListener('pointermove', mouseMove);

// mausposition
function mouseMove(){
  mouse.x = (event.clientX / window.innerWidth) *2 -1;
  mouse.y = -(event.clientY / window.innerHeight) *2 +1;
}




function animate() {

  controls.update();
  if (camera.zoom !== lastZoom){
    renderSongs();
    lastZoom = camera.zoom;
  }

  //Raycaster, um Songtitel und Artist zu identifzieren
  raycaster.setFromCamera(mouse, camera);
  const pointed = raycaster.intersectObject(instancedMesh);  // trifft der Strahl ein Objekt
  if (pointed.length != 0){
    const instanceId = pointed[0].instanceId;
    const pointedSong = arrSongs[instanceId];  // das getroffene Songobjekt
    
    tooltipTitle.textContent = pointedSong.track_name;
    tooltipArtist.textContent = pointedSong.artist_name;
    tooltip.setAttribute('aria-hidden','false');


  }
  
  renderer.render( scene, camera );

}


init();

