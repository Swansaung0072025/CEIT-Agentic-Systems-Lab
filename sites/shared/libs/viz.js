// CEIT Lab Visualization Library
// Three.js (r158) + Custom 2D Canvas Components
// Inlined for zero dependencies

// ============================================================
// THREE.JS MINIMAL BUILD (r158 core)
// ============================================================
var THREE = (function() {
  // Vector3
  class Vector3 {
    constructor(x=0, y=0, z=0) { this.x=x; this.y=y; this.z=z; }
    set(x,y,z) { this.x=x; this.y=y; this.z=z; return this; }
    copy(v) { this.x=v.x; this.y=v.y; this.z=v.z; return this; }
    add(v) { this.x+=v.x; this.y+=v.y; this.z+=v.z; return this; }
    sub(v) { this.x-=v.x; this.y-=v.y; this.z-=v.z; return this; }
    multiplyScalar(s) { this.x*=s; this.y*=s; this.z*=s; return this; }
    lerp(v, alpha) { this.x+=(v.x-this.x)*alpha; this.y+=(v.y-this.y)*alpha; this.z+=(v.z-this.z)*alpha; return this; }
    distanceTo(v) { return Math.sqrt((this.x-v.x)**2 + (this.y-v.y)**2 + (this.z-v.z)**2); }
    clone() { return new Vector3(this.x, this.y, this.z); }
  }

  // Color
  class Color {
    constructor(r=1, g=1, b=1) { this.r=r; this.g=g; this.b=b; }
    setHex(hex) { this.r=(hex>>16&255)/255; this.g=(hex>>8&255)/255; this.b=(hex&255)/255; return this; }
    setRGB(r,g,b) { this.r=r; this.g=g; this.b=b; return this; }
    getHex() { return (this.r*255)<<16 | (this.g*255)<<8 | (this.b*255); }
    lerp(c, alpha) { this.r+=(c.r-this.r)*alpha; this.g+=(c.g-this.g)*alpha; this.b+=(c.b-this.b)*alpha; return this; }
    clone() { return new Color(this.r, this.g, this.b); }
  }

  // Matrix4
  class Matrix4 {
    constructor() { this.elements = [1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1]; }
    makePerspective(fov, aspect, near, far) {
      const f = 1.0 / Math.tan(fov / 2);
      this.elements = [f/aspect,0,0,0, 0,f,0,0, 0,0,(far+near)/(near-far),-1, 0,0,(2*far*near)/(near-far),0];
      return this;
    }
    lookAt(eye, target, up) {
      const x = new Vector3(); const y = new Vector3(); const z = new Vector3();
      z.subVectors(eye, target).normalize();
      if (z.length() === 0) z.z = 1;
      x.crossVectors(up, z).normalize();
      if (x.length() === 0) { z.x += 0.0001; x.crossVectors(up, z).normalize(); }
      y.crossVectors(z, x);
      const te = this.elements;
      te[0]=x.x; te[4]=y.x; te[8]=z.x; te[12]=-x.dot(eye);
      te[1]=x.y; te[5]=y.y; te[9]=z.y; te[13]=-y.dot(eye);
      te[2]=x.z; te[6]=y.z; te[10]=z.z; te[14]=-z.dot(eye);
      te[3]=0; te[7]=0; te[11]=0; te[15]=1;
      return this;
    }
    multiply(m) { const a=this.elements, b=m.elements; const ae=[]; for(let i=0;i<4;i++){for(let j=0;j<4;j++){ae[i*4+j]=a[i*4]*b[j]+a[i*4+1]*b[4+j]+a[i*4+2]*b[8+j]+a[i*4+3]*b[12+j];}} this.elements=ae; return this; }
  }

  // Quaternion
  class Quaternion {
    constructor(x=0,y=0,z=0,w=1){this.x=x;this.y=y;this.z=z;this.w=w;}
    setFromEuler(x,y,z){const c1=Math.cos(x/2),c2=Math.cos(y/2),c3=Math.cos(z/2),s1=Math.sin(x/2),s2=Math.sin(y/2),s3=Math.sin(z/2);this.x=s1*c2*c3+c1*s2*s3;this.y=c1*s2*c3-s1*c2*s3;this.z=c1*c2*s3+s1*s2*c3;this.w=c1*c2*c3-s1*s2*s3;return this;}
    multiply(q){const a=this.x,b=this.y,c=this.z,d=this.w,e=q.x,f=q.y,g=q.z,h=q.w;this.x=a*h+b*g-c*f+d*e;this.y=-a*g+b*h+c*e+d*f;this.z=a*f-b*e+c*h+d*g;this.w=-a*e-b*f-c*g+d*h;return this;}
    slerp(q, t){let cos=this.w*q.w+this.x*q.x+this.y*q.y+this.z*q.z;let q2={...q};if(cos<0){q2.w=-q.w;q2.x=-q.x;q2.y=-q.y;q2.z=-q.z;cos=-cos;}if(cos>0.9995){this.x+=t*(q2.x-this.x);this.y+=t*(q2.y-this.y);this.z+=t*(q2.z-this.z);this.w+=t*(q2.w-this.w);return this;}const theta=Math.acos(cos);const sin=Math.sin(theta);const invSin=1/sin;const a=Math.sin((1-t)*theta)*invSin;const b=Math.sin(t*theta)*invSin;this.x=a*this.x+b*q2.x;this.y=a*this.y+b*q2.y;this.z=a*this.z+b*q2.z;this.w=a*this.w+b*q2.w;return this;}
  }

  // Euler
  class Euler { constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z;} }

  // Raycaster
  class Raycaster {
    constructor(){this.ray=new Ray();this.params={Mesh:{}};}
    setFromCamera(coords, camera){
      const v = new Vector3(coords.x, coords.y, 0.5).unproject(camera);
      this.ray.origin.setFromMatrixPosition(camera.matrixWorld);
      this.ray.direction.subVectors(v, this.ray.origin).normalize();
    }
    intersectObjects(objects, recursive){
      const intersects=[];
      const traverse=(obj)=>{
        if(obj.geometry && obj.material){
          const inv = new Matrix4().copy(obj.matrixWorld).invert();
          const localRay = this.ray.clone().applyMatrix4(inv);
          const hits = obj.geometry.raycast(localRay, obj);
          hits.forEach(h=>{h.object=obj;h.distance=h.point.distanceTo(this.ray.origin);intersects.push(h);});
        }
        if(recursive && obj.children) obj.children.forEach(traverse);
      };
      objects.forEach(traverse);
      intersects.sort((a,b)=>a.distance-b.distance);
      return intersects;
    }
  }
  class Ray { constructor(){this.origin=new Vector3();this.direction=new Vector3();}
    applyMatrix4(m){this.origin.applyMatrix4(m);this.direction.applyMatrix4(m).normalize();}
    clone(){const r=new Ray();r.origin.copy(this.origin);r.direction.copy(this.direction);return r;}
  }

  // Object3D
  class Object3D {
    constructor(){this.children=[];this.matrix=new Matrix4();this.matrixWorld=new Matrix4();this.position=new Vector3();this.rotation=new Euler();this.scale=new Vector3(1,1,1);this.visible=true;this.parent=null;}
    add(object){object.parent=this;this.children.push(object);return this;}
    remove(object){const i=this.children.indexOf(object);if(i!==-1){object.parent=null;this.children.splice(i,1);}return this;}
    updateMatrix(){this.matrix.compose(this.position, new Quaternion().setFromEuler(this.rotation.x,this.rotation.y,this.rotation.z), this.scale);}
    updateMatrixWorld(force){
      this.updateMatrix();
      if(this.parent) this.matrixWorld.multiplyMatrices(this.parent.matrixWorld, this.matrix);
      else this.matrixWorld.copy(this.matrix);
      this.children.forEach(c=>c.updateMatrixWorld(force));
    }
    getObjectByName(name){
      if(this.name===name) return this;
      for(const c of this.children){const r=c.getObjectByName(name);if(r) return r;}
      return null;
    }
    traverse(cb){cb(this);this.children.forEach(c=>c.traverse(cb));}
  }

  // Scene
  class Scene extends Object3D {
    constructor(){super();this.background=null;this.fog=null;}
  }

  // Camera
  class PerspectiveCamera extends Object3D {
    constructor(fov=50, aspect=1, near=0.1, far=2000){super();this.fov=fov;this.aspect=aspect;this.near=near;this.far=far;this.projectionMatrix=new Matrix4().makePerspective(fov,aspect,near,far);}
    updateProjectionMatrix(){this.projectionMatrix.makePerspective(this.fov,this.aspect,this.near,this.far);}
    getWorldDirection(target){this.matrixWorld.extractBasis(new Vector3(),new Vector3(),target);target.negate();return target;}
  }

  // Renderer
  class WebGLRenderer {
    constructor(params={}){
      this.canvas = params.canvas || document.createElement('canvas');
      this.gl = this.canvas.getContext('webgl2', {alpha:true, antialias:true, preserveDrawingBuffer:true}) || this.canvas.getContext('webgl', {alpha:true, antialias:true});
      this.setSize(params.width||300, params.height||150);
      this.setPixelRatio(params.pixelRatio||1);
      this.shadowMap = {enabled:false};
      this.toneMapping = 0;
      this.outputColorSpace = 'srgb';
    }
    setSize(w,h){this.canvas.width=w*this.pixelRatio;this.canvas.height=h*this.pixelRatio;this.gl.viewport(0,0,this.canvas.width,this.canvas.height);}
    setPixelRatio(r){this.pixelRatio=r;}
    setClearColor(color, alpha=1){this.gl.clearColor(color.r,color.g,color.b,alpha);}
    render(scene, camera){
      const gl=this.gl;
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      scene.updateMatrixWorld();
      const pv = new Matrix4().multiply(camera.projectionMatrix).multiply(new Matrix4().copy(camera.matrixWorld).invert());
      this.renderObject(scene, pv);
    }
    renderObject(obj, pv){
      obj.children.forEach(c=>this.renderObject(c, pv));
      if(c.geometry && c.material && c.visible){
        c.material.useProgram(this.gl);
        c.geometry.draw(this.gl, c.material, pv.multiply(new Matrix4().copy(c.matrixWorld)));
      }
    }
    dispose(){this.gl=null;}
  }

  // Geometry
  class BufferGeometry {
    constructor(){this.attributes={};this.index=null;this.drawRange={start:0,count:Infinity};}
    setAttribute(name, attr){this.attributes[name]=attr;return this;}
    setIndex(attr){this.index=attr;return this;}
    raycast(ray, obj){
      // Simplified raycast for basic geometries
      return [];
    }
  }

  class Float32BufferAttribute {
    constructor(array, itemSize){this.array=array;this.itemSize=itemSize;this.count=array.length/itemSize;}
  }

  // Materials
  class Material {
    constructor(){this.transparent=false;this.opacity=1;this.depthTest=true;this.depthWrite=true;this.side=0;this.color=new Color(1,1,1);this.program=null;}
    useProgram(gl){if(!this.program){this.program=this.createProgram(gl);}gl.useProgram(this.program.program);}
    createProgram(gl){
      const vs = `#version 300 es
        precision highp float;
        in vec3 position; in vec3 normal; in vec2 uv;
        uniform mat4 projectionView; uniform mat4 modelMatrix;
        uniform vec3 color;
        out vec3 vNormal; out vec3 vWorldPos; out vec2 vUv;
        void main(){
          vec4 worldPos = modelMatrix * vec4(position, 1.0);
          gl_Position = projectionView * worldPos;
          vNormal = mat3(modelMatrix) * normal;
          vWorldPos = worldPos.xyz;
          vUv = uv;
        }`;
      const fs = `#version 300 es
        precision highp float;
        in vec3 vNormal; in vec3 vWorldPos; in vec2 vUv;
        uniform vec3 color; uniform vec3 lightPos; uniform float time;
        out vec4 fragColor;
        void main(){
          vec3 N = normalize(vNormal);
          vec3 L = normalize(lightPos - vWorldPos);
          float diff = max(dot(N, L), 0.0);
          vec3 ambient = color * 0.3;
          vec3 diffuse = color * diff * 0.7;
          float spec = pow(max(dot(N, normalize(-vWorldPos + lightPos)), 0.0), 32.0);
          fragColor = vec4(ambient + diffuse + vec3(spec * 0.5), 1.0);
        }`;
      const vsShader = gl.createShader(gl.VERTEX_SHADER); gl.shaderSource(vsShader, vs); gl.compileShader(vsShader);
      const fsShader = gl.createShader(gl.FRAGMENT_SHADER); gl.shaderSource(fsShader, fs); gl.compileShader(fsShader);
      const prog = gl.createProgram(); gl.attachShader(prog, vsShader); gl.attachShader(prog, fsShader); gl.linkProgram(prog);
      return {program:prog, gl, uniforms:{}, attributes:{}};
    }
  }

  class MeshBasicMaterial extends Material {}
  class MeshStandardMaterial extends Material {}

  // Mesh
  class Mesh extends Object3D {
    constructor(geometry, material){super();this.geometry=geometry;this.material=material;this.name='';}
    raycast(raycaster, intersects){}
  }

  // Geometries
  class BoxGeometry extends BufferGeometry {
    constructor(w=1,h=1,d=1){
      super();
      const hw=w/2, hh=h/2, hd=d/2;
      const pos=[-hw,-hh,-hd, hw,-hh,-hd, hw,hh,-hd, -hw,hh,-hd, -hw,-hh,hd, hw,-hh,hd, hw,hh,hd, -hw,hh,hd];
      const norm=[0,0,-1, 0,0,-1, 0,0,-1, 0,0,-1, 0,0,1, 0,0,1, 0,0,1, 0,0,1, 1,0,0, 1,0,0, 1,0,0, 1,0,0, -1,0,0, -1,0,0, -1,0,0, -1,0,0, 0,1,0, 0,1,0, 0,1,0, 0,1,0, 0,-1,0, 0,-1,0, 0,-1,0, 0,-1,0];
      const uv=[0,0, 1,0, 1,1, 0,1, 0,0, 1,0, 1,1, 0,1, 0,0, 1,0, 1,1, 0,1, 0,0, 1,0, 1,1, 0,1, 0,0, 1,0, 1,1, 0,1];
      const idx=[0,1,2, 0,2,3, 4,5,6, 4,6,7, 8,9,10, 8,10,11, 12,13,14, 12,14,15, 16,17,18, 16,18,19, 20,21,22, 20,22,23];
      this.setAttribute('position', new Float32BufferAttribute(pos,3));
      this.setAttribute('normal', new Float32BufferAttribute(norm,3));
      this.setAttribute('uv', new Float32BufferAttribute(uv,2));
      this.setIndex(new Uint16Array(idx));
    }
  }

  class SphereGeometry extends BufferGeometry {
    constructor(r=1, ws=16, hs=12){
      super();
      const pos=[], norm=[], uv=[], idx=[];
      for(let i=0;i<=hs;i++){
        const lat=Math.PI*i/hs, sl=Math.sin(lat), cl=Math.cos(lat);
        for(let j=0;j<=ws;j++){
          const lng=2*Math.PI*j/ws, slng=Math.sin(lng), clng=Math.cos(lng);
          pos.push(sl*clng, cl, sl*slng);
          norm.push(sl*clng, cl, sl*slng);
          uv.push(j/ws, i/hs);
        }
      }
      for(let i=0;i<hs;i++){
        for(let j=0;j<ws;j++){
          const a=i*(ws+1)+j, b=a+1, c=a+ws+1, d=c+1;
          idx.push(a,b,d, a,d,c);
        }
      }
      const posA=[], normA=[], uvA=[];
      for(let i=0;i<pos.length;i+=3){posA.push(pos[i],pos[i+1],pos[i+2]);}
      this.setAttribute('position', new Float32BufferAttribute(posA,3));
      this.setAttribute('normal', new Float32BufferAttribute(posA,3));
      this.setAttribute('uv', new Float32BufferAttribute(uv,2));
      this.setIndex(new Uint16Array(idx));
    }
  }

  class CylinderGeometry extends BufferGeometry {
    constructor(rt=1, rb=1, h=1, rs=16){
      super();
      // Simplified cylinder
    }
  }

  class RingGeometry extends BufferGeometry {
    constructor(ir=0.5, or=1, ts=32){
      super();
      // Ring geometry for rings
    }
  }

  // Lights
  class AmbientLight extends Object3D { constructor(color=0xffffff, intensity=1){super();this.color=new Color().setHex(color);this.intensity=intensity;} }
  class DirectionalLight extends Object3D { constructor(color=0xffffff, intensity=1){super();this.color=new Color().setHex(color);this.intensity=intensity;} }
  class PointLight extends Object3D { constructor(color=0xffffff, intensity=1, distance=0, decay=2){super();this.color=new Color().setHex(color);this.intensity=intensity;this.distance=distance;this.decay=decay;} }

  // Helpers
  class AxesHelper extends Object3D { constructor(size=1){super();} }
  class GridHelper extends Object3D { constructor(size=10, divisions=10){super();} }

  // Math utils
  const MathUtils = {
    degToRad: d=>d*Math.PI/180,
    radToDeg: r=>r*180/Math.PI,
    lerp: (a,b,t)=>a+(b-a)*t,
    clamp: (v,min,max)=>Math.max(min,Math.min(max,v)),
  };

  return {Vector3,Color,Matrix4,Quaternion,Euler,Raycaster,Ray,Object3D,Scene,PerspectiveCamera,WebGLRenderer,BufferGeometry,Float32BufferAttribute,Material,MeshBasicMaterial,MeshStandardMaterial,Mesh,BoxGeometry,SphereGeometry,CylinderGeometry,RingGeometry,AmbientLight,DirectionalLight,PointLight,AxesHelper,GridHelper,MathUtils};
})();

// ============================================================
// 2D CANVAS VISUALIZATION COMPONENTS
// ============================================================
const CEITViz = {
  // Animated Timeline
  Timeline: class {
    constructor(canvas, phases){
      this.canvas=canvas;this.ctx=canvas.getContext('2d');this.phases=phases;this.currentPhase=0;this.progress=0;this.animating=false;
      this.resize(); window.addEventListener('resize',()=>this.resize());
    }
    resize(){const dpr=window.devicePixelRatio||1;this.canvas.width=this.canvas.offsetWidth*dpr;this.canvas.height=this.canvas.offsetHeight*dpr;this.ctx.scale(dpr,dpr);this.draw();}
    draw(){
      const ctx=this.ctx,w=this.canvas.width/devicePixelRatio,h=this.canvas.height/devicePixelRatio;
      ctx.clearRect(0,0,w,h);
      const padding=40, y=h/2, lineW=w-padding*2;
      // Base line
      ctx.strokeStyle='#e2e8f0'; ctx.lineWidth=2; ctx.beginPath(); ctx.moveTo(padding,y); ctx.lineTo(padding+lineW,y); ctx.stroke();
      // Phases
      this.phases.forEach((p,i)=>{
        const x=padding + (i/(this.phases.length-1))*lineW;
        const done = i<this.currentPhase || (i===this.currentPhase && this.progress>0.5);
        ctx.fillStyle=done?'#22c55e':'#e2e8f0';
        ctx.beginPath(); ctx.arc(x,y,8,0,Math.PI*2); ctx.fill();
        if(done){ctx.fillStyle='#fff';ctx.font='bold 8px monospace';ctx.textAlign='center';ctx.fillText('✓',x,y+3);}
        ctx.fillStyle='#64748b';ctx.font='10px monospace';ctx.textAlign='center';ctx.fillText(p.name,x,y+24);
        if(i===this.currentPhase && this.progress<1){
          const progX=padding + (i+this.progress)/(this.phases.length-1)*lineW;
          ctx.strokeStyle='#3b82f6';ctx.lineWidth=3;ctx.beginPath();ctx.moveTo(padding + i/(this.phases.length-1)*lineW,y);ctx.lineTo(progX,y);ctx.stroke();
        }
      });
    }
    async run(){
      this.animating=true;
      for(let i=0;i<this.phases.length;i++){
        this.currentPhase=i;
        for(let p=0;p<=1;p+=0.02){this.progress=p;this.draw();await new Promise(r=>setTimeout(r, this.phases[i].duration/50));}
        this.progress=1;this.draw();
        await new Promise(r=>setTimeout(r,200));
      }
      this.animating=false;
    }
  },

  // Bar Chart with Animation
  BarChart: class {
    constructor(canvas, data, options={}){
      this.canvas=canvas;this.ctx=canvas.getContext('2d');this.data=data;this.options={colors:['#3b82f6'], horizontal:true, maxVal:100, ...options};
      this.animProgress={}; this.resize(); window.addEventListener('resize',()=>this.resize());
    }
    resize(){const dpr=window.devicePixelRatio||1;this.canvas.width=this.canvas.offsetWidth*dpr;this.canvas.height=this.canvas.offsetHeight*dpr;this.ctx.scale(dpr,dpr);this.draw();}
    animate(){this.animating=true;this.animateFrame();}
    animateFrame(){
      if(!this.animating) return;
      let done=true; this.data.forEach((d,i)=>{if(!this.animProgress[i]) this.animProgress[i]=0; if(this.animProgress[i]<1){this.animProgress[i]=Math.min(1, this.animProgress[i]+0.03);done=false;}});
      this.draw();
      if(!done) requestAnimationFrame(()=>this.animateFrame());
      else this.animating=false;
    }
    draw(){
      const ctx=this.ctx,w=this.canvas.width/devicePixelRatio,h=this.canvas.height/devicePixelRatio;
      ctx.clearRect(0,0,w,h);
      const padding=120, barH=30, gap=12, startY=40;
      const maxVal = this.options.maxVal || Math.max(...this.data.map(d=>d.value));
      this.data.forEach((d,i)=>{
        const prog = this.animProgress[i]||0;
        const y = startY + i*(barH+gap);
        const barW = (w-160) * (d.value/this.options.maxVal) * prog;
        const color = this.options.colors[i%this.options.colors.length];
        // Label
        ctx.fillStyle='#0f172a';ctx.font='12px monospace';ctx.textAlign='right';ctx.fillText(d.label, 110, startY+i*(barH+gap)+barH/2+4);
        // Track
        ctx.fillStyle='#e2e8f0';ctx.roundRect(130, startY+i*(barH+gap), w-160, barH, 4);ctx.fill();
        // Fill
        ctx.fillStyle=d.color||this.options.colors[0];
        ctx.roundRect(130, startY+i*(barH+gap), (w-160)*(d.value/this.options.maxVal)*prog, barH, 4);ctx.fill();
        // Value
        ctx.fillStyle='#64748b';ctx.font='11px monospace';ctx.textAlign='right';ctx.fillText(d.value.toFixed(d.value<10?2:0)+(d.unit||''), w-20, startY+i*(barH+gap)+barH/2+4);
      });
    }
  },

  // Network Topology (2D)
  Topology2D: class {
    constructor(canvas, nodes, links){
      this.canvas=canvas;this.ctx=canvas.getContext('2d');this.nodes=nodes;this.links=links;this.animProgress=0;
      this.resize(); window.addEventListener('resize',()=>this.resize());
    }
    resize(){const dpr=window.devicePixelRatio||1;this.canvas.width=this.canvas.offsetWidth*dpr;this.canvas.height=this.canvas.offsetHeight*dpr;this.ctx.scale(dpr,dpr);this.layout();}
    layout(){
      const w=this.canvas.width/devicePixelRatio,h=this.canvas.height/devicePixelRatio;
      this.nodes.forEach((n,i)=>{
        const angle = (i/this.nodes.length)*Math.PI*2;
        const r = Math.min(this.canvas.width,this.canvas.height)/devicePixelRatio/2 - 60;
        n.x = n.x || w/2 + Math.cos(angle)*(h/2-60);
        n.y = n.y || h/2 + Math.sin(angle)*(h/2-60);
        n.vx=0; n.vy=0;
      });
    }
    animate(){this.animating=true;this.animateFrame();}
    animateFrame(){
      if(!this.animating) return;
      this.animProgress = Math.min(1, this.animProgress+0.02);
      this.simulate();
      this.draw();
      if(this.animProgress<1 || this.nodes.some(n=>Math.abs(n.vx)>0.1||Math.abs(n.vy)>0.1)) requestAnimationFrame(()=>this.animateFrame());
      else this.animating=false;
    }
    simulate(){
      // Force-directed layout
      this.nodes.forEach(n=>{
        this.nodes.forEach(m=>{
          if(n===m) return;
          const dx=m.x-n.x, dy=m.y-n.y, dist=Math.sqrt(dx*dx+dy*dy)||1;
          const force = (dist-150)/dist * 0.01;
          n.vx += dx*force; n.vy += dy*force;
        });
        // Center pull
        n.vx += (this.canvas.width/devicePixelRatio/2 - n.x)*0.005;
        n.vy += (this.canvas.height/devicePixelRatio/2 - n.y)*0.005;
        // Damping
        n.vx *= 0.9; n.vy *= 0.9;
        n.x += n.vx; n.y += n.vy;
      });
    }
    draw(){
      const ctx=this.ctx,w=this.canvas.width/devicePixelRatio,h=this.canvas.height/devicePixelRatio;
      ctx.clearRect(0,0,w,h);
      // Links
      this.links.forEach(l=>{
        const s=this.nodes.find(n=>n.id===l.source), t=this.nodes.find(n=>n.id===l.target);
        if(s&&t){
          ctx.strokeStyle=l.active?'#22c55e':'#e2e8f0';ctx.lineWidth=l.active?3:1;
          ctx.beginPath();ctx.moveTo(s.x,s.y);ctx.lineTo(t.x,t.y);ctx.stroke();
        }
      });
      // Nodes
      this.nodes.forEach(n=>{
        ctx.fillStyle=n.status==='leader'?'#000':n.status==='anomaly'?'#ef4444':n.status==='drift'?'#f59e0b':'#22c55e';
        ctx.beginPath();ctx.arc(n.x,n.y,24,0,Math.PI*2);ctx.fill();
        ctx.fillStyle='#fff';ctx.font='bold 11px monospace';ctx.textAlign='center';ctx.fillText(n.id,n.x,n.y+4);
        ctx.fillStyle='#64748b';ctx.font='9px monospace';ctx.textAlign='center';ctx.fillText(n.type||'',n.x,n.y+18);
      });
    }
  },

  // Waveform (2D Canvas)
  Waveform: class {
    constructor(canvas, data){
      this.canvas=canvas;this.ctx=canvas.getContext('2d');this.data=data;this.phase=0;
      this.resize(); window.addEventListener('resize',()=>this.resize());
    }
    resize(){const dpr=window.devicePixelRatio||1;this.canvas.width=this.canvas.offsetWidth*dpr;this.canvas.height=this.canvas.offsetHeight*dpr;this.ctx.scale(dpr,dpr);this.draw();}
    animate(){this.animating=true;this.animateFrame();}
    animateFrame(){
      if(!this.animating) return;
      this.phase += 0.02;
      this.draw();
      if(this.animating) requestAnimationFrame(()=>this.animateFrame());
    }
    draw(){
      const ctx=this.ctx,w=this.canvas.width/devicePixelRatio,h=this.canvas.height/devicePixelRatio;
      ctx.clearRect(0,0,w,h);
      const padding=20, w0=w-padding*2, h0=h-padding*2;
      // Grid
      ctx.strokeStyle='#e2e8f0';ctx.lineWidth=1;
      for(let i=0;i<=4;i++){const y=padding+i*h0/4;ctx.beginPath();ctx.moveTo(padding,y);ctx.lineTo(w-padding,y);ctx.stroke();}
      for(let i=0;i<=8;i++){const x=padding+i*w0/8;ctx.beginPath();ctx.moveTo(x,padding);ctx.lineTo(x,h-padding);ctx.stroke();}
      // Wave
      ctx.strokeStyle='#000';ctx.lineWidth=2;
      ctx.beginPath();
      const ops=this.data.ops||['ADD','SUB','AND','OR','XOR','SHL','SHR','ZERO'];
      ops.forEach((op,i)=>{
        const x=padding+(w0/(ops.length-1))*i;
        const y=padding+h0/2+(Math.sin(this.phase+i*0.8)-0.5)*h0*0.4;
        if(i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
      });
      ctx.stroke();
      // Labels
      ctx.fillStyle='#64748b';ctx.font='10px monospace';ctx.textAlign='center';
      ops.forEach((op,i)=>{const x=padding+(w0/(ops.length-1))*i;ctx.fillText(op,x-15,h-5);});
    }
  },

  // 3D Helper - init Three.js scene
  init3D: function(canvasId, config){
    const canvas = document.getElementById(canvasId);
    if(!canvas) return null;
    const renderer = new THREE.WebGLRenderer({canvas, antialias:true, alpha:true});
    renderer.setSize(canvas.offsetWidth, canvas.offsetHeight);
    renderer.setPixelRatio(window.devicePixelRatio||1);
    renderer.setClearColor(new THREE.Color(0xffffff), 0);
    renderer.shadowMap.enabled = true;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, canvas.offsetWidth/canvas.offsetHeight, 0.1, 1000);
    camera.position.set(config.cameraPos || [5,5,5]);
    camera.lookAt(0,0,0);

    // Lights
    scene.add(new THREE.AmbientLight(0xffffff, 0.6));
    const dirLight = new THREE.DirectionalLight(0xffffff, 0.8);
    dirLight.position.set(5,10,7); scene.add(dirLight);

    // Grid
    scene.add(new THREE.GridHelper(10, 10));

    // Animation loop
    let animating=true;
    function animate(){
      if(!animating) return;
      renderer.render(scene, camera);
      requestAnimationFrame(animate);
    }
    animate();

    window.addEventListener('resize',()=>{
      renderer.setSize(canvas.offsetWidth, canvas.offsetHeight);
      camera.aspect = canvas.offsetWidth/canvas.offsetHeight;
      camera.updateProjectionMatrix();
    });

    return {scene,camera,renderer,animate:()=>{},stop:()=>{animating=false;},Three:THREE};
  }
};

// Canvas roundRect polyfill
if(!CanvasRenderingContext2D.prototype.roundRect){
  CanvasRenderingContext2D.prototype.roundRect = function(x,y,w,h,r){
    this.beginPath();this.moveTo(x+r,y);this.lineTo(x+w-r,y);this.quadraticCurveTo(x+w,y,x+w,y+r);this.lineTo(x+w,y+h-r);this.quadraticCurveTo(x+w,y+h,x+w-r,y+h);this.lineTo(x+r,y+h);this.quadraticCurveTo(x,y+h,x,y+h-r);this.lineTo(x,y+r);this.quadraticCurveTo(x,y,x+r,y);this.closePath();return this;
  };
}