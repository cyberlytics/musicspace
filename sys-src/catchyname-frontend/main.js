import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';


const scene = new THREE.Scene();
const renderer = new THREE.WebGLRenderer();
renderer.setSize( window.innerWidth, window.innerHeight );
document.body.appendChild( renderer.domElement );

const camera = new THREE.OrthographicCamera(  window.innerWidth/ - 2,  window.innerWidth / 2, window.innerHeight / 2, window.innerHeight / - 2, 1, 1000 );

camera.zoom = 1.5; 
camera.updateProjectionMatrix();
scene.add( camera );

const count = 2000;
const geometry = new THREE.PlaneGeometry(5,5 );
const material = new THREE.MeshBasicMaterial({ color: 0x00ffcc, side: THREE.DoubleSide });
const instancedMesh = new THREE.InstancedMesh(geometry, material, count);

const dummy = new THREE.Object3D();

// 2000 dummy objekte (songs) erstellen in der map
for (let i=0; i < count; i++){           
  const x = (Math.random() - 0.5) * 1200;
  const y = (Math.random ()- 0.5) * 900;
  const popularity = Math.random() *90;
  const z = popularity;

  dummy.position.set(x,y,z);
  dummy.updateMatrix();
  instancedMesh.setMatrixAt(i, dummy.matrix);


}

scene.add( instancedMesh );

camera.position.set( 0, 0, 100 );

const controls = new OrbitControls( camera, renderer.domElement );
controls.enableRotate = false;
//controls.mouseButtons = {
//  LEFT: THREE.MOUSE.PAN,   // Linksklick verschiebt die Karte
//  MIDDLE: THREE.MOUSE.DOLLY, // Mausrad zoomt
//  RIGHT: THREE.MOUSE.NONE
//};
controls.update();

const dummy2 = new THREE.Object3D();
function animate() {

  controls.update();
  const currentZoom = camera.zoom;
 
  
  for (let i=0; i < count; i++){
    instancedMesh.getMatrixAt(i, dummy2.matrix);
    dummy2.matrix.decompose(dummy2.position, dummy2.quaternion, dummy2.scale);

    const requiredPopularity = 120 / currentZoom;  // treshold

    if (dummy2.position.z < requiredPopularity){
      dummy2.scale.set(0,0,0);  // ausblenden bei geringer Popularität für den jeweiligen Zoom
    } else {
      let baseSize = 3 / currentZoom; 
      
      // macht populaere Songs (hoher Z-Wert) etwas groesser
      const popularityBonus = 1 + (dummy2.position.z / 90); 
      const finalSize = baseSize * popularityBonus;

      dummy2.scale.set(finalSize, finalSize, 1);
    }

    dummy2.updateMatrix();
    instancedMesh.setMatrixAt(i, dummy2.matrix);

  }
  instancedMesh.instanceMatrix.needsUpdate = true;
  renderer.render( scene, camera );

}


renderer.setAnimationLoop( animate );

