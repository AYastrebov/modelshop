// three.js model viewer. Imported lazily (see Viewer.svelte) so the gallery never loads three.
import {
  AmbientLight,
  LineSegments,
  EdgesGeometry,
  Box3,
  BufferGeometry,
  DirectionalLight,
  GridHelper,
  Group,
  HemisphereLight,
  Line,
  LineBasicMaterial,
  Material,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  PerspectiveCamera,
  Scene,
  Vector3,
  WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { ThreeMFLoader } from 'three/addons/loaders/3MFLoader.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { auth } from './auth.svelte';

export type ViewFormat = 'stl' | '3mf';

/** Bed size in mm, from the server's bed setting. */
const bed = () => Math.max(auth.info?.bed?.[0] ?? 256, auth.info?.bed?.[1] ?? 256);
const VIEW_DIR = new Vector3(1, -1.25, 0.85).normalize();

function disposeObject(root: Object3D): void {
  root.traverse((o) => {
    const mesh = o as Mesh;
    (mesh.geometry as BufferGeometry | undefined)?.dispose();
    const mat = mesh.material as Material | Material[] | undefined;
    for (const m of Array.isArray(mat) ? mat : mat ? [mat] : []) {
      for (const v of Object.values(m)) (v as { isTexture?: boolean; dispose?: () => void })?.isTexture && v.dispose();
      m.dispose();
    }
  });
}

export class ModelViewer {
  private renderer: WebGLRenderer;
  private scene = new Scene();
  private camera = new PerspectiveCamera(35, 1, 1, 5000);
  private controls: OrbitControls;
  private bed = new Group();
  private model: Object3D | null = null;
  private observer: ResizeObserver;
  private frame = 0;
  private loadId = 0;
  private disposed = false;
  private size = new Vector3(1, 1, 1);

  constructor(private host: HTMLElement) {
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    const canvas = this.renderer.domElement;
    canvas.style.cssText = 'display:block;width:100%;height:100%;touch-action:none';
    // reachable by keyboard: arrows turn the part, + and - zoom, 0 frames it again
    canvas.tabIndex = 0;
    canvas.addEventListener('keydown', this.onKey);
    host.append(canvas);

    // CAD convention: Z is up, the bed is the XY plane
    this.camera.up.set(0, 0, 1);

    // Workshop lighting: the key light stays put above the bed, so faces keep their own
    // brightness as the part turns and its shape reads. A weak light on the camera keeps
    // whatever faces the viewer from going black.
    this.scene.add(new AmbientLight(0xffffff, 0.1), new HemisphereLight(0xffffff, 0x3a3a44, 0.55));
    const key = new DirectionalLight(0xffffff, 1.7);
    key.position.set(-0.55, -0.85, 1.25);
    const rim = new DirectionalLight(0xffffff, 0.45);
    rim.position.set(0.9, 0.7, 0.4);
    this.scene.add(key, rim);
    const fill = new DirectionalLight(0xffffff, 0.3);
    fill.position.set(0, 0, 1);
    this.camera.add(fill);
    this.scene.add(this.camera);

    const grid = new GridHelper(bed(), 16, 0x8a8a94, 0x8a8a94);
    grid.rotation.x = Math.PI / 2;
    for (const m of [grid.material].flat()) {
      m.transparent = true;
      m.opacity = 0.28;
      m.depthWrite = false;
    }
    const h = bed() / 2;
    const outline = new Line(
      new BufferGeometry().setFromPoints(
        [
          [-h, -h],
          [h, -h],
          [h, h],
          [-h, h],
          [-h, -h],
        ].map(([x, y]) => new Vector3(x, y, 0)),
      ),
      new LineBasicMaterial({ color: 0xff7800, transparent: true, opacity: 0.7 }),
    );
    this.bed.add(grid, outline);
    this.scene.add(this.bed);

    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.zoomToCursor = true;
    this.controls.addEventListener('change', this.requestRender);

    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(host);
    this.resize();
    this.resetView();
  }

  private requestRender = (): void => {
    if (this.frame || this.disposed) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      this.renderer.render(this.scene, this.camera);
    });
  };

  private resize(): void {
    const w = this.host.clientWidth;
    const h = this.host.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    // render now: a cleared canvas would flash until the next frame
    this.renderer.render(this.scene, this.camera);
  }

  private clearModel(): void {
    if (!this.model) return;
    this.scene.remove(this.model);
    disposeObject(this.model);
    this.model = null;
  }

  /** Load a model, replacing the current one. A newer call wins over a slower earlier one. */
  async load(url: string, format: ViewFormat, onProgress?: (fraction: number) => void): Promise<void> {
    const id = ++this.loadId;
    const progress = (e: ProgressEvent) => {
      if (id === this.loadId && e.lengthComputable && e.total) onProgress?.(e.loaded / e.total);
    };

    let object: Object3D;
    if (format === 'stl') {
      const geometry = await new STLLoader().loadAsync(url, progress);
      if (!geometry.hasAttribute('normal')) geometry.computeVertexNormals();
      const material = new MeshStandardMaterial({
        color: geometry.hasAttribute('color') ? 0xffffff : 0xff8a24,
        vertexColors: geometry.hasAttribute('color'),
        roughness: 0.7,
        metalness: 0,
      });
      const mesh = new Mesh(geometry, material);
      // crease lines give flat-shaded CAD parts their shape; skip them on heavy meshes
      const triangles = (geometry.index ? geometry.index.count : geometry.getAttribute('position').count) / 3;
      if (triangles < 300_000) {
        mesh.add(
          new LineSegments(
            new EdgesGeometry(geometry, 28),
            new LineBasicMaterial({ color: 0x1d1d20, transparent: true, opacity: 0.45 }),
          ),
        );
      }
      object = mesh;
    } else {
      object = await new ThreeMFLoader().loadAsync(url, progress);
    }

    if (id !== this.loadId || this.disposed) {
      disposeObject(object);
      return;
    }

    // centre on the bed and rest on it
    object.updateMatrixWorld(true);
    const box = new Box3().setFromObject(object);
    if (box.isEmpty()) {
      disposeObject(object);
      throw new Error('The file contains no geometry.');
    }
    const centre = box.getCenter(new Vector3());
    object.position.sub(new Vector3(centre.x, centre.y, box.min.z));
    box.getSize(this.size);

    this.clearModel();
    this.model = object;
    this.scene.add(object);
    this.resetView();
  }

  /** Frame the current model (or the empty bed) from the default three-quarter angle. */
  resetView(): void {
    const size = this.model ? this.size : new Vector3(bed() * 0.6, bed() * 0.6, 1);
    const radius = Math.max(size.length() / 2, 1);
    const target = new Vector3(0, 0, this.model ? size.z / 2 : 0);
    const vFov = (this.camera.fov * Math.PI) / 180;
    const hFov = 2 * Math.atan(Math.tan(vFov / 2) * this.camera.aspect);
    const distance = (radius / Math.sin(Math.min(vFov, hFov) / 2)) * 1.08;
    this.camera.position.copy(target).addScaledVector(VIEW_DIR, distance);
    this.camera.near = Math.max(distance / 200, 0.05);
    this.camera.far = Math.max(distance * 20, 4000);
    this.camera.updateProjectionMatrix();
    this.controls.target.copy(target);
    this.controls.minDistance = radius * 0.05;
    this.controls.maxDistance = Math.max(distance * 8, 1500);
    this.controls.update();
    this.requestRender();
  }

  private onKey = (e: KeyboardEvent): void => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const offset = this.camera.position.clone().sub(this.controls.target);
    const step = Math.PI / 24;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      offset.applyAxisAngle(new Vector3(0, 0, 1), e.key === 'ArrowLeft' ? -step : step);
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      const right = new Vector3().crossVectors(offset, this.camera.up).normalize();
      const turned = offset.clone().applyAxisAngle(right, e.key === 'ArrowUp' ? step : -step);
      // stop short of looking straight down or up, where "left" and "right" lose their meaning
      if (Math.abs(turned.clone().normalize().z) < 0.985) offset.copy(turned);
    } else if (e.key === '+' || e.key === '=') {
      offset.multiplyScalar(0.87);
    } else if (e.key === '-' || e.key === '_') {
      offset.multiplyScalar(1.15);
    } else if (e.key === '0' || e.key === 'Home') {
      e.preventDefault();
      this.resetView();
      return;
    } else {
      return;
    }
    e.preventDefault();
    this.camera.position.copy(this.controls.target).add(offset);
    this.controls.update();
    this.requestRender();
  };

  /** Size of the model on show, in mm (x, y, z), or null while there is none. */
  get modelSize(): [number, number, number] | null {
    return this.model ? [this.size.x, this.size.y, this.size.z] : null;
  }

  setLabel(text: string): void {
    this.renderer.domElement.setAttribute('aria-label', text);
    this.renderer.domElement.setAttribute('role', 'img');
  }

  setBedVisible(visible: boolean): void {
    this.bed.visible = visible;
    this.requestRender();
  }

  dispose(): void {
    this.disposed = true;
    this.loadId++;
    cancelAnimationFrame(this.frame);
    this.observer.disconnect();
    this.controls.removeEventListener('change', this.requestRender);
    this.renderer.domElement.removeEventListener('keydown', this.onKey);
    this.controls.dispose();
    this.clearModel();
    disposeObject(this.bed);
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    this.renderer.domElement.remove();
  }
}
