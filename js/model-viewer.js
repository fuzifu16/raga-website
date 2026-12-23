/* ============================================================
   RAGA 瑞基 - 3D 模型查看器
   基于 Three.js + OrbitControls + GLTFLoader
   用法： new ModelViewer(container, { modelUrl: 'models/xxx.glb' })
   ============================================================ */

const THREE_BASE = 'vendor/three/';
const THREE_ADDONS = 'vendor/three/addons/';

/** 取当前语言的翻译文本 */
function t(key, fallback) {
  try {
    var lang = (window.I18N && window.I18N.currentLang) ? window.I18N.currentLang : 'zh';
    var d = window.i18nData && window.i18nData[lang];
    if (d && d[key]) return d[key];
  } catch (e) { /* ignore */ }
  return fallback;
}

let _threePromise = null;

/** 懒加载 three.js（只加载一次，多处复用） */
function loadThree() {
  if (_threePromise) return _threePromise;
  _threePromise = (async () => {
    const [THREE, { OrbitControls }, { GLTFLoader }] = await Promise.all([
      import(/* @vite-ignore */ `${THREE_BASE}three.module.min.js`),
      import(/* @vite-ignore */ `${THREE_ADDONS}controls/OrbitControls.js`),
      import(/* @vite-ignore */ `${THREE_ADDONS}loaders/GLTFLoader.js`)
    ]);
    return { THREE, OrbitControls, GLTFLoader };
  })();
  return _threePromise;
}

/** 把 importmap 形式的 addon 引用改写为本地相对路径 */
function patchAddonImports(THREE) {
  // OrbitControls / GLTFLoader 内部通过 'three' 裸说明符导入，
  // 这里用 importmap 保证它们能解析到本地 three.module.min.js
  if (!window.__ragaThreeMap) {
    const map = document.createElement('script');
    map.type = 'importmap';
    map.textContent = JSON.stringify({
      imports: {
        'three': `${THREE_BASE}three.module.min.js`,
        'three/addons/': THREE_ADDONS
      }
    });
    document.head.appendChild(map);
    window.__ragaThreeMap = true;
  }
  return THREE;
}

class ModelViewer {
  /**
   * @param {HTMLElement} container 挂载容器
   * @param {Object} opts
   *   modelUrl  {string} glb/gltf 路径（必填）
   *   height   {string|number} 画布高度，默认 100%
   *   autoRotate {boolean} 是否自动旋转，默认 true
   *   background {number} 背景色，默认浅灰
   *   onLoaded {Function} 加载完成回调
   */
  constructor(container, opts = {}) {
    this.container = container;
    this.opts = Object.assign({
      modelUrl: '',
      height: '100%',
      autoRotate: true,
      background: 0xf2f4f7,
      onLoaded: null
    }, opts);

    this.model = null;
    this.mixer = null;
    this.clock = null;
    this._raf = null;
    this._destroyed = false;
    this._resizeObserver = null;
    this._autoRotate = this.opts.autoRotate;
    this._viewHome = { pos: null, target: null };

    this._buildDom();
    this._init();
  }

  /* ---------- DOM ---------- */
  _buildDom() {
    const c = this.container;
    c.classList.add('mv-root');
    c.innerHTML = '';

    // 画布宿主
    this.stage = document.createElement('div');
    this.stage.className = 'mv-stage';
    c.appendChild(this.stage);

    // 加载中
    this.loader = document.createElement('div');
    this.loader.className = 'mv-loader';
    this.loader.innerHTML = `<div class="mv-spinner"></div><span class="mv-loader-text">${t('detail.model_loading', '3D 模型加载中…')}</span>`;
    c.appendChild(this.loader);

    // 错误提示
    this.errorBox = document.createElement('div');
    this.errorBox.className = 'mv-error';
    this.errorBox.style.display = 'none';
    c.appendChild(this.errorBox);

    // 工具栏
    this.toolbar = document.createElement('div');
    this.toolbar.className = 'mv-toolbar';
    this.toolbar.innerHTML = `
      <button type="button" class="mv-btn active" data-act="rotate" title="${t('detail.model_auto_rotate', '自动旋转')}">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 3v6h-6"/></svg>
      </button>
      <button type="button" class="mv-btn" data-act="reset" title="${t('detail.model_reset', '复位视角')}">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 3v6h6"/></svg>
      </button>
      <button type="button" class="mv-btn" data-act="screenshot" title="${t('detail.model_screenshot', '截图')}">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>
      </button>
      <button type="button" class="mv-btn" data-act="fullscreen" title="${t('detail.model_fullscreen', '全屏')}">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/></svg>
      </button>`;
    c.appendChild(this.toolbar);

    // 操作提示
    this.hint = document.createElement('div');
    this.hint.className = 'mv-hint';
    this.hint.textContent = t('detail.model_hint', '拖动旋转 · 滚轮缩放 · 右键平移');
    c.appendChild(this.hint);

    this.toolbar.addEventListener('click', (e) => {
      const btn = e.target.closest('.mv-btn');
      if (!btn) return;
      const act = btn.dataset.act;
      if (act === 'rotate') this.toggleAutoRotate();
      else if (act === 'reset') this.resetView();
      else if (act === 'screenshot') this.screenshot();
      else if (act === 'fullscreen') this.toggleFullscreen();
    });

    // 首次交互后隐藏提示
    const hideHint = () => {
      this.hint.classList.add('hide');
      this.stage.removeEventListener('pointerdown', hideHint);
    };
    this.stage.addEventListener('pointerdown', hideHint);
  }

  /* ---------- 初始化 ---------- */
  async _init() {
    try {
      const { THREE, OrbitControls, GLTFLoader } = await loadThree();
      if (this._destroyed) return;
      this.THREE = THREE;
      patchAddonImports(THREE);

      const { clientWidth: w, clientHeight: h } = this.stage;
      const width = w || 600;
      const height = h || 450;

      // 场景
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(this.opts.background);
      this.scene = scene;

      // 相机
      const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 5000);
      camera.position.set(120, 90, 160);
      this.camera = camera;

      // 渲染器
      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.setSize(width, height);
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.stage.appendChild(renderer.domElement);
      this.renderer = renderer;

      // 灯光：半球光 + 主平行光 + 补光
      const hemi = new THREE.HemisphereLight(0xffffff, 0xb0b8c4, 2.2);
      scene.add(hemi);

      const key = new THREE.DirectionalLight(0xffffff, 2.4);
      key.position.set(120, 180, 140);
      key.castShadow = true;
      key.shadow.mapSize.width = 2048;
      key.shadow.mapSize.height = 2048;
      key.shadow.camera.near = 1;
      key.shadow.camera.far = 1000;
      key.shadow.bias = -0.0008;
      scene.add(key);

      const fill = new THREE.DirectionalLight(0xffffff, 0.8);
      fill.position.set(-140, 90, -100);
      scene.add(fill);

      const rim = new THREE.DirectionalLight(0xffffff, 0.6);
      rim.position.set(0, 60, -180);
      scene.add(rim);

      // 地面
      const ground = new THREE.Mesh(
        new THREE.CircleGeometry(400, 64),
        new THREE.MeshPhongMaterial({ color: 0xdfe3e8, shininess: 12 })
      );
      ground.rotation.x = -Math.PI / 2;
      ground.receiveShadow = true;
      ground.name = '__ground__';
      scene.add(ground);
      this.ground = ground;

      // 控制器
      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.06;
      controls.autoRotate = this._autoRotate;
      controls.autoRotateSpeed = 1.6;
      controls.minDistance = 20;
      controls.maxDistance = 2000;
      controls.maxPolarAngle = Math.PI * 0.92;
      controls.target.set(0, 40, 0);
      this.controls = controls;

      // 加载模型
      const loader = new GLTFLoader();
      loader.load(
        this.opts.modelUrl,
        (gltf) => {
          if (this._destroyed) return;
          this.model = gltf.scene;

          this.model.traverse((obj) => {
            if (obj.isMesh) {
              obj.castShadow = true;
              obj.receiveShadow = true;
              if (obj.material) {
                // 统一色调管理，避免不同来源材质偏色
                if (Array.isArray(obj.material)) obj.material.forEach(m => (m.needsUpdate = true));
                else obj.material.needsUpdate = true;
              }
            }
          });

          scene.add(this.model);

          if (gltf.animations && gltf.animations.length) {
            this.mixer = new THREE.AnimationMixer(this.model);
            gltf.animations.forEach((clip) => this.mixer.clipAction(clip).play());
          }

          this.frameModel();
          this.loader.classList.add('hide');
          this.toolbar.classList.add('ready');
          if (typeof this.opts.onLoaded === 'function') this.opts.onLoaded(this.model);
        },
        (xhr) => {
          if (xhr && xhr.total) {
            const pct = Math.round((xhr.loaded / xhr.total) * 100);
            const t = this.loader.querySelector('.mv-loader-text');
            if (t) t.textContent = `3D 模型加载中… ${pct}%`;
          }
        },
        (err) => {
          console.warn('[ModelViewer] 模型加载失败:', err);
          this.loader.classList.add('hide');
          this.errorBox.style.display = 'flex';
          this.errorBox.innerHTML = `<span>${t('detail.model_failed', '3D 模型加载失败')}</span>`;
        }
      );

      this.clock = new THREE.Clock();
      this._animate();
      this._bindResize();
    } catch (err) {
      console.error('[ModelViewer] 初始化失败:', err);
      this.loader.classList.add('hide');
      this.errorBox.style.display = 'flex';
      this.errorBox.innerHTML = '<span>3D 引擎加载失败</span>';
    }
  }

  /* ---------- 视角自适应 ---------- */
  frameModel() {
    const THREE = this.THREE;
    if (!this.model) return;

    // 计算包围盒
    const box = new THREE.Box3().setFromObject(this.model);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z) || 1;

    // 模型移动到原点，地面落在模型底部
    this.model.position.x -= center.x;
    this.model.position.z -= center.z;
    this.model.position.y -= box.min.y;

    // 重新计算
    const box2 = new THREE.Box3().setFromObject(this.model);
    const size2 = box2.getSize(new THREE.Vector3());
    const center2 = box2.getCenter(new THREE.Vector3());
    const radius = Math.max(size2.x, size2.y, size2.z) / 2;

    // 相机沿 45° 俯视
    const dist = radius * 2.6 + size2.y * 0.4;
    const dir = new THREE.Vector3(1, 0.72, 1).normalize();
    this.camera.position.copy(center2.clone().add(dir.multiplyScalar(dist)));
    this.camera.near = Math.max(dist / 1000, 0.1);
    this.camera.far = dist * 20;
    this.camera.updateProjectionMatrix();

    this.controls.target.copy(center2);
    this.controls.minDistance = radius * 0.4;
    this.controls.maxDistance = dist * 4;
    this.controls.update();

    // 记录初始视角用于复位
    this._viewHome = {
      pos: this.camera.position.clone(),
      target: this.controls.target.clone()
    };

    // 地面贴合模型宽度
    const gr = Math.max(size2.x, size2.z) * 0.9 + 10;
    this.ground.scale.setScalar(gr / 400);
  }

  resetView() {
    if (!this._viewHome.pos) return;
    this.camera.position.copy(this._viewHome.pos);
    this.controls.target.copy(this._viewHome.target);
    this.controls.update();
  }

  toggleAutoRotate() {
    this._autoRotate = !this._autoRotate;
    this.controls.autoRotate = this._autoRotate;
    const btn = this.toolbar.querySelector('[data-act="rotate"]');
    if (btn) btn.classList.toggle('active', this._autoRotate);
  }

  toggleFullscreen() {
    const el = this.container;
    if (!document.fullscreenElement) {
      if (el.requestFullscreen) el.requestFullscreen();
    } else {
      document.exitFullscreen();
    }
  }

  screenshot() {
    if (!this.renderer) return;
    this.renderer.render(this.scene, this.camera);
    const url = this.renderer.domElement.toDataURL('image/png');
    const a = document.createElement('a');
    a.href = url;
    a.download = 'raga-3d-view.png';
    a.click();
  }

  /* ---------- 尺寸自适应 ---------- */
  _bindResize() {
    this._resizeObserver = new ResizeObserver(() => this._onResize());
    this._resizeObserver.observe(this.stage);
    window.addEventListener('resize', this._onResizeBound = () => this._onResize());
  }

  _onResize() {
    if (!this.renderer || !this.camera) return;
    const w = this.stage.clientWidth;
    const h = this.stage.clientHeight;
    if (!w || !h) return;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h, false);
  }

  /* ---------- 渲染循环 ---------- */
  _animate() {
    if (this._destroyed) return;
    this._raf = requestAnimationFrame(() => this._animate());
    const dt = this.clock.getDelta();
    if (this.mixer) this.mixer.update(dt);
    if (this.controls) this.controls.update();
    if (this.renderer && this.scene && this.camera) {
      this.renderer.render(this.scene, this.camera);
    }
  }

  /* ---------- 销毁 ---------- */
  destroy() {
    this._destroyed = true;
    if (this._raf) cancelAnimationFrame(this._raf);
    if (this._resizeObserver) this._resizeObserver.disconnect();
    if (this._onResizeBound) window.removeEventListener('resize', this._onResizeBound);
    if (this.controls) this.controls.dispose();
    if (this.renderer) {
      this.renderer.dispose();
      if (this.renderer.domElement && this.renderer.domElement.parentNode) {
        this.renderer.domElement.parentNode.removeChild(this.renderer.domElement);
      }
    }
    this.container.innerHTML = '';
  }
}

window.ModelViewer = ModelViewer;
window.loadThree = loadThree;
