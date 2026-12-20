/**
 * 小猫 MOSS· 具身空间操作系统 V4.0 — 双层数字孪生空间 + UnrealBloom 光学辉光 + 三机位电影运镜引擎
 *   上层 (Y=+1.1)：漫威级体积光立体神经元意识主核
 *   下层 (Y=-3.5)：强透视三维极坐标空间沙盘 + 3D 线框四驱战车孪生体 + 目标锁定信标 + 神经脐带光束
 *   三机位切换：core（意识主核） | overwatch（空间俯冲 42°） | chase（贴地追击视角）
 */
(function (root) {
  'use strict';

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function lerp(a, b, k) { return a + (b - a) * k; }

  function makeCrispSparkTexture(THREE) {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const x = c.getContext('2d');
    const g = x.createRadialGradient(32, 32, 0, 32, 32, 30);
    g.addColorStop(0.0, 'rgba(255,255,255,1)');
    g.addColorStop(0.2, 'rgba(255,240,198,0.94)');
    g.addColorStop(0.5, 'rgba(255,186,78,0.32)');
    g.addColorStop(1.0, 'rgba(255,140,24,0)');
    x.fillStyle = g;
    x.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  }

  const SPECTRA = {
    amber: {
      heart: 0xfff2cc, core: 0xffbe55, emissive: 0xff8c1a, edge: 0xffe29e,
      synapse: 0xffaa33, soma: 0xffe6a8, pulse: 0xfff7de,
      shell: 0xff9e2c, shellEdge: 0xffd57c, ringMain: 0xffbe55, ringSub: 0x38e2ff,
    },
    cyan: {
      heart: 0xe6fbff, core: 0x38e2ff, emissive: 0x0099ff, edge: 0xa4f6ff,
      synapse: 0x22d8ff, soma: 0xc2f8ff, pulse: 0xffffff,
      shell: 0x00c2ff, shellEdge: 0x8ef3ff, ringMain: 0x38e2ff, ringSub: 0xffbe55,
    },
    crimson: {
      heart: 0xffe2df, core: 0xff4d5e, emissive: 0xff1e38, edge: 0xffb38a,
      synapse: 0xff5247, soma: 0xffc6bd, pulse: 0xfff0ed,
      shell: 0xff2e44, shellEdge: 0xff9e66, ringMain: 0xff4d5e, ringSub: 0xffbe55,
    },
  };

  const CAM_VIEWS = {
    core:      { pos: [0, 0.35, 16.2],    look: [0, -0.55, 0],     fov: 44 },
    overwatch: { pos: [-9.2, 8.6, 12.8],  look: [0.2, -2.8, -0.3], fov: 47 },
    chase:     { pos: [0.3, -2.15, 4.4],  look: [-1.6, -2.85, 1.0], fov: 40 },
  };

  /**
   * 3D 程序化雕塑：猫猫 MOSS × 暗夜金四驱战车（匹配 IP 主视觉：宇航头盔 + 双猫耳 + 悬浮光环 + 额头松果红金镜头 + 冰青扫描锥）
   */
  function buildCatMossRoverAssembly(THREE, scale) {
    const sc = scale || 1.0;
    const root = new THREE.Group();
    root.scale.setScalar(sc);

    // 材质表（暗夜蓝金属 + 香槟金 + 奶橘毛绒 + 珍珠黑宇航头盔）
    const matBody = new THREE.MeshStandardMaterial({ color: 0x1a253d, metalness: 0.56, roughness: 0.34 });
    const matDark = new THREE.MeshStandardMaterial({ color: 0x111622, metalness: 0.35, roughness: 0.72 });
    const matGold = new THREE.MeshStandardMaterial({ color: 0xeab962, metalness: 0.84, roughness: 0.22, emissive: 0x4a2f08, emissiveIntensity: 0.22 });
    const matTire = new THREE.MeshStandardMaterial({ color: 0x0e121b, metalness: 0.14, roughness: 0.86 });
    const matFur = new THREE.MeshStandardMaterial({ color: 0xf5e2cc, metalness: 0.04, roughness: 0.82 });
    const matGinger = new THREE.MeshStandardMaterial({ color: 0xd99b63, metalness: 0.04, roughness: 0.84 });
    const matBlush = new THREE.MeshBasicMaterial({ color: 0xff92a8, transparent: true, opacity: 0.52 });
    const matPink = new THREE.MeshStandardMaterial({ color: 0xf7a2b2, roughness: 0.65, metalness: 0.02 });
    const matEye = new THREE.MeshStandardMaterial({ color: 0x0c090b, metalness: 0.25, roughness: 0.05 });
    const matHelmet = new THREE.MeshStandardMaterial({ color: 0x2f2726, metalness: 0.62, roughness: 0.24 });
    const matAmberGlow = new THREE.MeshStandardMaterial({ color: 0xffca5a, emissive: 0xe68a14, emissiveIntensity: 0.62, roughness: 0.18, metalness: 0.22 });
    const matHeadlight = new THREE.MeshBasicMaterial({ color: 0xfff3c8 });
    const matLens = new THREE.MeshBasicMaterial({ color: 0xff4d5e });
    const matHalo = new THREE.MeshBasicMaterial({ color: 0xffe49e, transparent: true, opacity: 0.96 });
    const matWireGold = new THREE.LineBasicMaterial({ color: 0xffbe55, transparent: true, opacity: 0.42, blending: THREE.AdditiveBlending });
    const matWireCyan = new THREE.LineBasicMaterial({ color: 0x38e2ff, transparent: true, opacity: 0.32, blending: THREE.AdditiveBlending });

    // --- 1. 四驱暗夜蓝 × 香槟金战车底盘（车头朝 +X） ---
    const chassisGeo = new THREE.BoxGeometry(1.42, 0.24, 0.92);
    const chassis = new THREE.Mesh(chassisGeo, matBody);
    chassis.position.set(0, 0.02, 0);
    root.add(chassis);
    const chassisWire = new THREE.LineSegments(new THREE.EdgesGeometry(chassisGeo), matWireGold);
    chassisWire.position.copy(chassis.position);
    root.add(chassisWire);

    // 车头引擎盖 & 驾驶舱后靠背
    const hoodGeo = new THREE.BoxGeometry(0.52, 0.17, 0.82);
    const hood = new THREE.Mesh(hoodGeo, matBody);
    hood.position.set(0.42, 0.19, 0);
    root.add(hood);

    const seatBack = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.34, 0.80), matBody);
    seatBack.position.set(-0.56, 0.25, 0);
    root.add(seatBack);

    // 两侧香槟金侧裙与轮眉护板
    [-0.47, 0.47].forEach((zSide) => {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(1.26, 0.06, 0.06), matGold);
      rail.position.set(0.02, 0.14, zSide);
      root.add(rail);
      const step = new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.05, 0.12), matGold);
      step.position.set(-0.02, -0.07, zSide * 1.03);
      root.add(step);
    });

    // 香槟金前防撞杠
    const bullH = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.026, 0.62, 10), matGold);
    bullH.rotation.x = Math.PI / 2;
    bullH.position.set(0.76, 0.02, 0);
    root.add(bullH);
    [-0.22, 0.22].forEach((zp) => {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.024, 0.18, 10), matGold);
      post.position.set(0.75, -0.04, zp);
      root.add(post);
    });

    // 车头双暖光 LED 大灯 + 雾灯 + 尾灯
    [-0.26, 0.26].forEach((zl) => {
      const bezel = new THREE.Mesh(new THREE.CylinderGeometry(0.078, 0.082, 0.05, 16), matGold);
      bezel.rotation.z = Math.PI / 2;
      bezel.position.set(0.71, 0.06, zl);
      const lamp = new THREE.Mesh(new THREE.CircleGeometry(0.062, 16), matHeadlight);
      lamp.rotation.y = Math.PI / 2;
      lamp.position.set(0.737, 0.06, zl);
      root.add(bezel, lamp);

      const fog = new THREE.Mesh(new THREE.SphereGeometry(0.044, 12, 10), matAmberGlow);
      fog.position.set(0.61, 0.28, zl * 1.18);
      root.add(fog);
    });
    const tailBar = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.05, 0.44), matLens);
    tailBar.position.set(-0.71, 0.10, 0);
    root.add(tailBar);

    // 迷你方向盘
    const steer = new THREE.Mesh(new THREE.TorusGeometry(0.11, 0.017, 8, 22), matGold);
    steer.rotation.y = Math.PI / 2;
    steer.rotation.z = -0.35;
    steer.position.set(0.32, 0.36, 0);
    root.add(steer);

    // --- 2. 四颗厚实暗夜越野胎 + 香槟金深凹轮毂 ---
    const wheels = [];
    const tireGeo = new THREE.CylinderGeometry(0.27, 0.27, 0.21, 20);
    tireGeo.rotateX(Math.PI / 2);
    const rimGeo = new THREE.CylinderGeometry(0.155, 0.155, 0.225, 16);
    rimGeo.rotateX(Math.PI / 2);
    const hubGeo = new THREE.CylinderGeometry(0.065, 0.065, 0.238, 12);
    hubGeo.rotateX(Math.PI / 2);
    const spokeGeo = new THREE.BoxGeometry(0.25, 0.032, 0.23);

    [[-0.45, -0.07, 0.52], [0.45, -0.07, 0.52], [-0.45, -0.07, -0.52], [0.45, -0.07, -0.52]].forEach((wp) => {
      const wg = new THREE.Group();
      wg.position.set(wp[0], wp[1], wp[2]);
      wg.add(new THREE.Mesh(tireGeo, matTire));
      wg.add(new THREE.Mesh(rimGeo, matGold));
      wg.add(new THREE.Mesh(hubGeo, matDark));
      wg.add(new THREE.Mesh(spokeGeo, matDark));
      wg.add(new THREE.LineSegments(new THREE.EdgesGeometry(tireGeo, 18), matWireCyan));
      root.add(wg);
      wheels.push(wg);
    });

    // --- 3. 3D 雕塑萌系「猫猫 MOSS」驾驶员 ---
    const catPilot = new THREE.Group();
    catPilot.position.set(-0.04, 0.16, 0);
    root.add(catPilot);

    // 圆滚滚奶橘身体 + 胸前浅橘条纹
    const torso = new THREE.Mesh(new THREE.SphereGeometry(0.29, 20, 16), matFur);
    torso.scale.set(0.96, 1.05, 1.06);
    torso.position.set(0, 0.22, 0);
    catPilot.add(torso);

    // 两只搭在方向盘上的毛绒小爪子
    [-0.145, 0.145].forEach((zp) => {
      const paw = new THREE.Mesh(new THREE.SphereGeometry(0.082, 14, 12), matFur);
      paw.scale.set(1.25, 0.82, 0.92);
      paw.position.set(0.27, 0.22, zp);
      catPilot.add(paw);
    });

    // 翘起的小毛绒猫尾巴
    [
      { p: [-0.28, 0.18, 0.04], r: 0.072, m: matFur },
      { p: [-0.36, 0.26, 0.09], r: 0.066, m: matGinger },
      { p: [-0.41, 0.36, 0.13], r: 0.060, m: matFur },
      { p: [-0.43, 0.45, 0.15], r: 0.055, m: matGinger },
    ].forEach((seg) => {
      const s = new THREE.Mesh(new THREE.SphereGeometry(seg.r, 12, 10), seg.m);
      s.position.set(seg.p[0], seg.p[1], seg.p[2]);
      catPilot.add(s);
    });

    // 可微动转头的猫猫 MOSS 头部 + 宇航头盔 + 悬浮光环 + 额头松果镜头
    const catHead = new THREE.Group();
    catHead.position.set(0.04, 0.68, 0);
    catPilot.add(catHead);

    // 奶橘小猫脸蛋
    const face = new THREE.Mesh(new THREE.SphereGeometry(0.325, 24, 20), matFur);
    face.scale.set(0.94, 0.89, 1.03);
    catHead.add(face);

    // 额头三道萌系小橘斑纹
    [-0.07, 0, 0.07].forEach((zt, idx) => {
      const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.095 - Math.abs(idx - 1) * 0.02, 0.024), matGinger);
      stripe.position.set(0.275, 0.135, zt);
      stripe.rotation.z = -0.32;
      catHead.add(stripe);
    });

    // 水汪汪大黑眼睛 + 高光星点 + 粉红腮红 + 粉嫩小鼻子
    [-0.115, 0.115].forEach((ze) => {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.068, 16, 14), matEye);
      eye.position.set(0.265, -0.012, ze);
      catHead.add(eye);

      const glint1 = new THREE.Mesh(new THREE.SphereGeometry(0.021, 10, 8), matHeadlight);
      glint1.position.set(0.324, 0.015, ze - (ze > 0 ? 0.018 : -0.018));
      const glint2 = new THREE.Mesh(new THREE.SphereGeometry(0.011, 8, 8), matHeadlight);
      glint2.position.set(0.322, -0.032, ze + (ze > 0 ? 0.014 : -0.014));
      catHead.add(glint1, glint2);

      const cheek = new THREE.Mesh(new THREE.SphereGeometry(0.055, 12, 10), matBlush);
      cheek.scale.set(0.35, 0.65, 1.0);
      cheek.position.set(0.268, -0.086, ze * 1.56);
      catHead.add(cheek);
    });
    const nose = new THREE.Mesh(new THREE.SphereGeometry(0.024, 10, 8), matPink);
    nose.scale.set(0.75, 0.72, 1.15);
    nose.position.set(0.312, -0.056, 0);
    catHead.add(nose);

    // 珍珠黑宇航头盔外壳（正面 +X 留出圆润视窗）
    const helmetShell = new THREE.Mesh(
      new THREE.SphereGeometry(0.39, 28, 22, -Math.PI * 0.67, Math.PI * 1.34, 0.0, Math.PI * 0.88),
      matHelmet
    );
    catHead.add(helmetShell);

    // 香槟金面罩圆环 & 颈圈
    const visorRim = new THREE.Mesh(new THREE.TorusGeometry(0.322, 0.026, 12, 36), matGold);
    visorRim.rotation.y = Math.PI / 2;
    visorRim.position.set(0.185, -0.01, 0);
    catHead.add(visorRim);

    const collar = new THREE.Mesh(new THREE.TorusGeometry(0.285, 0.034, 10, 32), matGold);
    collar.rotation.x = Math.PI / 2;
    collar.position.set(0, -0.285, 0);
    catHead.add(collar);

    // 头盔两侧香槟金耳罩 + 顶部双发光琥珀半球灯 + 透出头盔的毛绒猫耳
    [-1, 1].forEach((side) => {
      const pod = new THREE.Mesh(new THREE.CylinderGeometry(0.10, 0.112, 0.068, 18), matGold);
      pod.rotation.x = Math.PI / 2;
      pod.position.set(-0.02, -0.02, side * 0.395);
      const podCap = new THREE.Mesh(new THREE.CylinderGeometry(0.068, 0.068, 0.076, 16), matHelmet);
      podCap.rotation.x = Math.PI / 2;
      podCap.position.copy(pod.position);
      catHead.add(pod, podCap);

      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.088, 16, 12), matAmberGlow);
      dome.scale.set(1.05, 0.72, 1.0);
      dome.position.set(0.145, 0.305, side * 0.175);
      catHead.add(dome);

      const earGroup = new THREE.Group();
      earGroup.position.set(-0.03, 0.365, side * 0.215);
      earGroup.rotation.x = side * 0.26;
      earGroup.rotation.z = -0.10;
      const earOuter = new THREE.Mesh(new THREE.ConeGeometry(0.118, 0.25, 14), matFur);
      const earInner = new THREE.Mesh(new THREE.ConeGeometry(0.068, 0.165, 12), matPink);
      earInner.position.set(0.036, -0.012, 0);
      earGroup.add(earOuter, earInner);
      catHead.add(earGroup);
    });

    // 标志性额头方形红金 MOSS 摄像头模组（松果 CAM 化身！）
    const camBezel = new THREE.Mesh(new THREE.BoxGeometry(0.12, 0.145, 0.155), matGold);
    camBezel.position.set(0.305, 0.245, 0);
    camBezel.rotation.z = -0.24;
    const camInner = new THREE.Mesh(new THREE.BoxGeometry(0.13, 0.112, 0.122), matDark);
    camInner.position.copy(camBezel.position);
    camInner.rotation.copy(camBezel.rotation);
    const lensRing = new THREE.Mesh(new THREE.CylinderGeometry(0.048, 0.048, 0.032, 20), matLens);
    lensRing.rotation.z = Math.PI / 2 - 0.24;
    lensRing.position.set(0.368, 0.260, 0);
    const lensCore = new THREE.Mesh(new THREE.SphereGeometry(0.022, 10, 8), matHeadlight);
    lensCore.position.set(0.382, 0.264, 0);
    catHead.add(camBezel, camInner, lensRing, lensCore);

    // 额头射出的冰青色体积全息扫描光锥
    const coneGeo = new THREE.ConeGeometry(0.92, 3.35, 20, 1, true);
    coneGeo.translate(0, -1.675, 0);
    coneGeo.rotateZ(Math.PI / 2);
    const roverConeMat = new THREE.MeshBasicMaterial({
      color: 0x38e2ff, transparent: true, opacity: 0.085, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false,
    });
    const scanCone = new THREE.Mesh(coneGeo, roverConeMat);
    scanCone.position.set(0.38, 0.255, 0);
    const coneWireGeo = new THREE.ConeGeometry(0.92, 3.35, 10, 1, true);
    coneWireGeo.translate(0, -1.675, 0);
    coneWireGeo.rotateZ(Math.PI / 2);
    const scanConeWire = new THREE.LineSegments(new THREE.WireframeGeometry(coneWireGeo), new THREE.LineBasicMaterial({
      color: 0x38e2ff, transparent: true, opacity: 0.26, blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    scanConeWire.position.copy(scanCone.position);
    catHead.add(scanCone, scanConeWire);

    // 车头前方悬浮 3D 前视全息投影屏（实时映射松果 CAM / X5 第一人称画面）
    const fpvCanvas = document.createElement('canvas');
    fpvCanvas.width = 320;
    fpvCanvas.height = 214;
    const fpvCtx = fpvCanvas.getContext('2d');
    const fpvTex = new THREE.CanvasTexture(fpvCanvas);
    fpvTex.minFilter = THREE.LinearFilter;
    fpvTex.magFilter = THREE.LinearFilter;

    const fpvGroup = new THREE.Group();
    fpvGroup.position.set(1.78, 1.24, 0);
    fpvGroup.rotation.y = Math.PI / 2;

    const fpvGeo = new THREE.PlaneGeometry(1.32, 0.88);
    const fpvMat = new THREE.MeshBasicMaterial({
      map: fpvTex, transparent: true, opacity: 0.24, side: THREE.DoubleSide, depthWrite: false,
    });
    const fpvScreen = new THREE.Mesh(fpvGeo, fpvMat);
    fpvGroup.add(fpvScreen);

    const fpvFrameMat = new THREE.LineBasicMaterial({
      color: 0x38e2ff, transparent: true, opacity: 0.56, blending: THREE.AdditiveBlending,
    });
    const fpvFrame = new THREE.LineSegments(new THREE.EdgesGeometry(fpvGeo), fpvFrameMat);
    fpvGroup.add(fpvFrame);

    const fpvOuterGeo = new THREE.PlaneGeometry(1.42, 0.98);
    const fpvOuterFrame = new THREE.LineSegments(new THREE.EdgesGeometry(fpvOuterGeo), new THREE.LineBasicMaterial({
      color: 0xffbe55, transparent: true, opacity: 0.30, blending: THREE.AdditiveBlending,
    }));
    fpvOuterFrame.position.z = -0.02;
    fpvGroup.add(fpvOuterFrame);
    root.add(fpvGroup);

    // 从松果镜头连向 3D 全息屏四角的投影光线束
    const rayVerts = [
      0.38, 1.09, 0,  1.78, 1.68, -0.66,
      0.38, 1.09, 0,  1.78, 1.68,  0.66,
      0.38, 1.09, 0,  1.78, 0.80, -0.66,
      0.38, 1.09, 0,  1.78, 0.80,  0.66,
    ];
    const fpvRayMat = new THREE.LineBasicMaterial({
      color: 0x38e2ff, transparent: true, opacity: 0.16, blending: THREE.AdditiveBlending, depthWrite: false,
    });
    const fpvRays = new THREE.LineSegments(
      new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(rayVerts, 3)),
      fpvRayMat
    );
    root.add(fpvRays);

    // 头顶悬浮发光香槟金光环（Halo）
    const catHalo = new THREE.Mesh(new THREE.TorusGeometry(0.205, 0.017, 10, 44), matHalo);
    catHalo.rotation.x = Math.PI / 2;
    catHalo.position.set(0.0, 0.61, 0);
    catHead.add(catHalo);

    // 专属温暖补光 + 冰青轮廓边光，确保猫猫与暗夜金战车立体通透且不过曝
    const localKey = new THREE.PointLight(0xffe1a8, 0.92, 8.5, 1.4);
    localKey.position.set(1.35, 1.85, 1.45);
    const localRim = new THREE.PointLight(0x4de2ff, 0.85, 8.0, 1.4);
    localRim.position.set(-1.35, 1.35, -1.25);
    root.add(localKey, localRim);

    return { root, wheels, catHead, catHalo, roverConeMat, lensRing, fpvCanvas, fpvCtx, fpvTex, fpvMat, fpvFrameMat, fpvRayMat, fpvGroup };
  }

  class JarvisBountyCore {
    constructor(canvas) {
      this.canvas = canvas;
      this.spectrum = 'amber';
      this.viewMode = 'core';
      this.targetExpand = 0.20;
      this.currentExpand = 0.20;
      this.roverState = 'idle';
      this.telemetry = { wheelLeftMms: 0, wheelRightMms: 0, bearingDeg: 0, distanceM: 3.2, rollDeg: 0, pitchDeg: 0 };
      this.pulseBoost = 0;
      this.disposed = false;
      this.hidden = false;
      this.clock = new THREE.Clock();

      this.camCur = new THREE.Vector3(...CAM_VIEWS.core.pos);
      this.camTgt = new THREE.Vector3(...CAM_VIEWS.core.pos);
      this.lookCur = new THREE.Vector3(...CAM_VIEWS.core.look);
      this.lookTgt = new THREE.Vector3(...CAM_VIEWS.core.look);
      this.fovCur = CAM_VIEWS.core.fov;
      this.fovTgt = CAM_VIEWS.core.fov;
      this.zoomOffset = 0;

      this.mouse = { x: 0, y: 0 };
      this.pointer = { down: false, x: 0, y: 0, rotX: 0.08, rotY: 0, targetRotX: 0.08, targetRotY: 0 };
      this.chaseOrbit = { yaw: 0, pitch: 0, targetYaw: 0, targetPitch: 0 };
      this.joy = { vx: 0, vz: 0, active: false, lastTs: 0 };
      this.manualPose = { active: false, x: -2.8, z: 1.75, yaw: 0.53 };
      this.fpvActive = false;
      this.fpvHasFrame = false;

      this._initScene();
      this._buildUpperCore();
      this._buildSpatialTwinStage();
      this._bindEvents();
      this._animate();
    }

    _initScene() {
      this.renderer = new THREE.WebGLRenderer({
        canvas: this.canvas,
        antialias: true,
        alpha: false,
        powerPreference: 'high-performance',
      });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.renderer.setSize(window.innerWidth, window.innerHeight, false);
      this.renderer.setClearColor(0x03050a, 1);
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.12;

      this.scene = new THREE.Scene();
      this.scene.fog = new THREE.FogExp2(0x03050a, 0.018);

      this.camera = new THREE.PerspectiveCamera(44, window.innerWidth / window.innerHeight, 0.1, 180);
      this.camera.position.copy(this.camCur);

      this.composer = null;
      if (THREE.EffectComposer && THREE.RenderPass && THREE.UnrealBloomPass) {
        this.composer = new THREE.EffectComposer(this.renderer);
        this.composer.addPass(new THREE.RenderPass(this.scene, this.camera));
        this.bloomPass = new THREE.UnrealBloomPass(
          new THREE.Vector2(window.innerWidth, window.innerHeight),
          0.62, 0.48, 0.22
        );
        this.composer.addPass(this.bloomPass);
      }

      this.scene.add(new THREE.AmbientLight(0xfff4df, 0.72));
      const keyDir = new THREE.DirectionalLight(0xffe8c2, 1.15);
      keyDir.position.set(8, 14, 10);
      this.scene.add(keyDir);
      this.coreLight = new THREE.PointLight(0xffbe55, 2.8, 42, 1.35);
      this.coreLight.position.set(0, 1.2, 2.5);
      this.scene.add(this.coreLight);

      const rim = new THREE.PointLight(0x38e2ff, 1.05, 46);
      rim.position.set(-12, 6, -10);
      this.scene.add(rim);

      this.sparkTex = makeCrispSparkTexture(THREE);
    }

    _buildUpperCore() {
      const sp = SPECTRA[this.spectrum];
      this.coreRoot = new THREE.Group();
      this.coreRoot.position.set(0, 0.85, 0);
      this.scene.add(this.coreRoot);

      // 1. 中心折射晶核
      this.heartMat = new THREE.MeshBasicMaterial({ color: sp.heart, transparent: true, opacity: 0.95 });
      this.heartMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(0.54, 2), this.heartMat);
      this.coreRoot.add(this.heartMesh);

      const crystalGeo = new THREE.IcosahedronGeometry(1.16, 1);
      this.crystalMat = new THREE.MeshPhysicalMaterial({
        color: sp.core, emissive: sp.emissive, emissiveIntensity: 0.48,
        roughness: 0.14, metalness: 0.12, transparent: true, opacity: 0.22,
        side: THREE.DoubleSide, depthWrite: false,
      });
      this.crystalMesh = new THREE.Mesh(crystalGeo, this.crystalMat);
      this.crystalEdgeMat = new THREE.LineBasicMaterial({
        color: sp.edge, transparent: true, opacity: 0.88, blending: THREE.AdditiveBlending,
      });
      this.crystalEdges = new THREE.LineSegments(new THREE.EdgesGeometry(crystalGeo, 8), this.crystalEdgeMat);
      this.coreRoot.add(this.crystalMesh, this.crystalEdges);

      // 2. 三层斐波那契立体神经元突触网
      this.neuronNodes = [];
      const shellRadii = [1.42, 2.38, 3.38];
      const shellCounts = [22, 48, 72];
      const ga = Math.PI * (3 - Math.sqrt(5));
      for (let s = 0; s < shellRadii.length; s++) {
        const rShell = shellRadii[s], cnt = shellCounts[s];
        for (let i = 0; i < cnt; i++) {
          const ny = 1 - (i / (cnt - 1)) * 2;
          const rr = Math.sqrt(Math.max(0, 1 - ny * ny));
          const th = ga * (i + s * 13);
          const j = 0.89 + ((i * 37 + s * 19) % 22) / 100;
          const v = new THREE.Vector3(Math.cos(th) * rr * rShell * j, ny * rShell * j, Math.sin(th) * rr * rShell * j);
          this.neuronNodes.push({ shell: s, base: v, cur: v.clone() });
        }
      }

      this.edgePairs = [];
      for (let a = 0; a < this.neuronNodes.length; a++) {
        const na = this.neuronNodes[a];
        let b1 = -1, b2 = -1, d1 = 999, d2 = 999;
        for (let b = a + 1; b < this.neuronNodes.length; b++) {
          const nb = this.neuronNodes[b];
          if (Math.abs(na.shell - nb.shell) > 1) continue;
          const dist = na.base.distanceTo(nb.base);
          if (dist < 2.12) {
            if (dist < d1) { d2 = d1; b2 = b1; d1 = dist; b1 = b; }
            else if (dist < d2) { d2 = dist; b2 = b; }
          }
        }
        if (b1 !== -1) this.edgePairs.push([a, b1]);
        if (b2 !== -1) this.edgePairs.push([a, b2]);
      }

      this.synapseLineGeo = new THREE.BufferGeometry();
      this.synapseLineGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.edgePairs.length * 6), 3));
      this.synapseLineMat = new THREE.LineBasicMaterial({
        color: sp.synapse, transparent: true, opacity: 0.36, blending: THREE.AdditiveBlending, depthWrite: false,
      });
      this.coreRoot.add(new THREE.LineSegments(this.synapseLineGeo, this.synapseLineMat));

      this.somaGeo = new THREE.BufferGeometry();
      this.somaGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.neuronNodes.length * 3), 3));
      this.somaMat = new THREE.PointsMaterial({
        map: this.sparkTex, color: sp.soma, size: 0.28, transparent: true, opacity: 0.92,
        blending: THREE.AdditiveBlending, depthWrite: false,
      });
      this.coreRoot.add(new THREE.Points(this.somaGeo, this.somaMat));

      this.pulseCount = 64;
      this.pulseStates = Array.from({ length: this.pulseCount }, (_, i) => ({
        edgeIdx: (i * 7) % Math.max(1, this.edgePairs.length),
        t: i / this.pulseCount,
        speed: 0.55 + (i % 5) * 0.22,
      }));
      this.pulseGeo = new THREE.BufferGeometry();
      this.pulseGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(this.pulseCount * 3), 3));
      this.pulseMat = new THREE.PointsMaterial({
        map: this.sparkTex, color: sp.pulse, size: 0.46, transparent: true, opacity: 0.98,
        blending: THREE.AdditiveBlending, depthWrite: false,
      });
      this.coreRoot.add(new THREE.Points(this.pulseGeo, this.pulseMat));

      // 3. 18 片带锐利金边的弧面半透明全息皮质
      this.shellSurfaceMat = new THREE.MeshPhysicalMaterial({
        color: sp.shell, emissive: sp.emissive, emissiveIntensity: 0.22,
        roughness: 0.16, transparent: true, opacity: 0.08, side: THREE.DoubleSide, depthWrite: false,
      });
      this.shellBorderMat = new THREE.LineBasicMaterial({
        color: sp.shellEdge, transparent: true, opacity: 0.58, blending: THREE.AdditiveBlending,
      });
      this.cortexShells = [];
      [
        { count: 6, ts: 0.40, tl: 0.52, r: 3.78 },
        { count: 6, ts: 1.20, tl: 0.66, r: 3.94 },
        { count: 6, ts: 2.08, tl: 0.52, r: 3.78 },
      ].forEach((bd, bIdx) => {
        for (let si = 0; si < bd.count; si++) {
          const ps = (si / bd.count) * Math.PI * 2 + bIdx * 0.35;
          const pl = (Math.PI * 2 / bd.count) * 0.66;
          const patchGeo = new THREE.SphereGeometry(bd.r, 16, 9, ps, pl, bd.ts, bd.tl);
          const holder = new THREE.Group();
          holder.add(new THREE.Mesh(patchGeo, this.shellSurfaceMat));
          holder.add(new THREE.LineSegments(new THREE.EdgesGeometry(patchGeo, 20), this.shellBorderMat));
          this.coreRoot.add(holder);
          const dir = new THREE.Vector3(-Math.cos(ps + pl * 0.5) * Math.sin(bd.ts + bd.tl * 0.5), Math.cos(bd.ts + bd.tl * 0.5), Math.sin(ps + pl * 0.5) * Math.sin(bd.ts + bd.tl * 0.5)).normalize();
          this.cortexShells.push({ holder, dir, phase: si * 0.9 + bIdx * 1.4 });
        }
      });

      // 4. 分段式精密星轨弧环
      this.ringMainMat = new THREE.MeshBasicMaterial({ color: sp.ringMain, transparent: true, opacity: 0.72, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
      this.ringSubMat = new THREE.MeshBasicMaterial({ color: sp.ringSub, transparent: true, opacity: 0.48, blending: THREE.AdditiveBlending, side: THREE.DoubleSide });
      this.astroRings = [];
      [
        { r: 4.45, tube: 0.020, arcs: 3, gap: 0.28, mat: this.ringMainMat, rx: 1.24, ry: 0.22, spd: 0.26 },
        { r: 4.92, tube: 0.014, arcs: 4, gap: 0.36, mat: this.ringSubMat,  rx: -0.66, ry: 0.48, spd: -0.20 },
        { r: 5.42, tube: 0.018, arcs: 2, gap: 0.42, mat: this.ringMainMat, rx: 0.32, ry: -0.74, spd: 0.16 },
      ].forEach((rs) => {
        const rg = new THREE.Group();
        rg.rotation.set(rs.rx, rs.ry, 0);
        const segArc = (Math.PI * 2 / rs.arcs) * (1 - rs.gap);
        for (let i = 0; i < rs.arcs; i++) {
          const m = new THREE.Mesh(new THREE.TorusGeometry(rs.r, rs.tube, 8, 52, segArc), rs.mat);
          m.rotation.z = (i / rs.arcs) * Math.PI * 2;
          rg.add(m);
        }
        rg.userData = { spd: rs.spd };
        this.astroRings.push(rg);
        this.coreRoot.add(rg);
      });
    }

    _buildSpatialTwinStage() {
      // 下层深透视三维空间沙盘 (Y = -3.75)：极坐标测距环 + 纵深消失点射线 + 3D 孪生战车 + 目标信标
      this.stageGroup = new THREE.Group();
      this.stageGroup.position.set(0, -3.75, 0);
      this.scene.add(this.stageGroup);

      // 纵深透视地平网格
      const gridLines = [];
      for (let x = -22; x <= 22; x += 2.2) gridLines.push(x, 0, 14, x, 0, -34);
      for (let z = 14; z >= -34; z -= 2.2) gridLines.push(-22, 0, z, 22, 0, z);
      const gridGeo = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(gridLines, 3));
      this.stageGroup.add(new THREE.LineSegments(gridGeo, new THREE.LineBasicMaterial({
        color: 0x2c4563, transparent: true, opacity: 0.22, blending: THREE.AdditiveBlending,
      })));

      // 极坐标测距刻度环
      this.polarRingMat = new THREE.MeshBasicMaterial({
        color: 0xffbe55, transparent: true, opacity: 0.22, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false,
      });
      [2.8, 5.2, 7.8, 10.6].forEach((r) => {
        const ring = new THREE.Mesh(new THREE.RingGeometry(r, r + 0.03, 96), this.polarRingMat);
        ring.rotation.x = -Math.PI / 2;
        ring.position.y = 0.02;
        this.stageGroup.add(ring);
      });

      // 扫描扇叶
      this.radarSweepMat = new THREE.MeshBasicMaterial({
        color: 0x38e2ff, transparent: true, opacity: 0.0, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false,
      });
      this.radarSweep = new THREE.Mesh(new THREE.CircleGeometry(7.8, 40, 0, Math.PI / 3.8), this.radarSweepMat);
      this.radarSweep.rotation.x = -Math.PI / 2;
      this.radarSweep.position.y = 0.03;
      this.stageGroup.add(this.radarSweep);

      // 3D 程序化雕塑：猫猫 MOSS × 暗夜金四驱战车数字孪生体 (WHEELTEC R1 + 松果 CAM)
      const builtRover = buildCatMossRoverAssembly(THREE, 1.24);
      this.roverNode = builtRover.root;
      this.roverNode.position.set(-2.4, 0.42, 1.4);
      this.stageGroup.add(this.roverNode);
      this.roverWheels = builtRover.wheels;
      this.catHead = builtRover.catHead;
      this.catHalo = builtRover.catHalo;
      this.roverConeMat = builtRover.roverConeMat;
      this.catLensMat = builtRover.lensRing.material;
      this.fpvCanvas = builtRover.fpvCanvas;
      this.fpvCtx = builtRover.fpvCtx;
      this.fpvTex = builtRover.fpvTex;
      this.fpvMat = builtRover.fpvMat;
      this.fpvFrameMat = builtRover.fpvFrameMat;
      this.fpvRayMat = builtRover.fpvRayMat;
      this.fpvGroup = builtRover.fpvGroup;
      this._drawFpvStandby();

      // 3D 目标锁定信标柱 + 悬浮发光几何星核球（与 IP 16:9 画面呼应！）
      this.targetBeacon = new THREE.Group();
      this.targetBeacon.position.set(3.2, 0, -1.8);
      const bCyl = new THREE.CylinderGeometry(0.45, 0.45, 2.2, 16, 1, true);
      this.beaconMat = new THREE.LineBasicMaterial({ color: 0x38e2ff, transparent: true, opacity: 0.42, blending: THREE.AdditiveBlending });
      const bMesh = new THREE.LineSegments(new THREE.EdgesGeometry(bCyl), this.beaconMat);
      bMesh.position.y = 1.1;
      this.beaconRing = new THREE.Mesh(new THREE.TorusGeometry(0.88, 0.025, 8, 48), new THREE.MeshBasicMaterial({ color: 0xffbe55, transparent: true, opacity: 0.78, blending: THREE.AdditiveBlending }));
      this.beaconRing.rotation.x = Math.PI / 2;
      this.beaconRing.position.y = 0.04;

      this.beaconStarCore = new THREE.Group();
      this.beaconStarCore.position.y = 1.05;
      const starCageGeo = new THREE.IcosahedronGeometry(0.46, 0);
      this.beaconStarCore.add(new THREE.LineSegments(new THREE.EdgesGeometry(starCageGeo), new THREE.LineBasicMaterial({ color: 0xffd578, transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending })));
      this.beaconStarCore.add(new THREE.Mesh(new THREE.OctahedronGeometry(0.22, 0), new THREE.MeshBasicMaterial({ color: 0xfff5d4 })));
      this.targetBeacon.add(bMesh, this.beaconRing, this.beaconStarCore);
      this.stageGroup.add(this.targetBeacon);

      // 连接上层小猫 MOSS意识核与下层 3D 战车的实时神经脐带光束
      this.umbilicalGeo = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute([0, 0.85, 0, -2.4, -3.2, 1.4], 3));
      this.umbilicalMat = new THREE.LineBasicMaterial({ color: 0xffbe55, transparent: true, opacity: 0.45, blending: THREE.AdditiveBlending });
      this.scene.add(new THREE.Line(this.umbilicalGeo, this.umbilicalMat));

      // 深空微粒星海
      const starPos = new Float32Array(360 * 3);
      for (let i = 0; i < 360; i++) {
        starPos[i * 3] = (Math.random() - 0.5) * 58;
        starPos[i * 3 + 1] = (Math.random() - 0.5) * 36;
        starPos[i * 3 + 2] = -6 - Math.random() * 34;
      }
      const starGeo = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(starPos, 3));
      this.scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({
        map: this.sparkTex, color: 0xffe0a3, size: 0.17, transparent: true, opacity: 0.4, blending: THREE.AdditiveBlending, depthWrite: false,
      })));
    }

    setCameraView(mode) {
      const spec = CAM_VIEWS[mode] || CAM_VIEWS.core;
      this.viewMode = mode;
      this.camTgt.set(spec.pos[0], spec.pos[1], spec.pos[2]);
      this.lookTgt.set(spec.look[0], spec.look[1], spec.look[2]);
      this.fovTgt = spec.fov;
      this.zoomOffset = 0;
      if (mode === 'chase') {
        this.chaseOrbit.targetYaw = 0;
        this.chaseOrbit.targetPitch = 0;
      }
    }

    setSpectrum(name) {
      const sp = SPECTRA[name];
      if (!sp) return;
      this.spectrum = name;
      this.heartMat.color.setHex(sp.heart);
      this.crystalMat.color.setHex(sp.core);
      this.crystalMat.emissive.setHex(sp.emissive);
      this.crystalEdgeMat.color.setHex(sp.edge);
      this.synapseLineMat.color.setHex(sp.synapse);
      this.somaMat.color.setHex(sp.soma);
      this.pulseMat.color.setHex(sp.pulse);
      this.shellSurfaceMat.color.setHex(sp.shell);
      this.shellSurfaceMat.emissive.setHex(sp.emissive);
      this.shellBorderMat.color.setHex(sp.shellEdge);
      this.ringMainMat.color.setHex(sp.ringMain);
      this.ringSubMat.color.setHex(sp.ringSub);
      this.coreLight.color.setHex(sp.core);
      this.umbilicalMat.color.setHex(sp.ringMain);
      this.pulseBoost = 1.0;
    }

    setExpand(val) {
      this.targetExpand = clamp(Number(val) || 0, 0, 1);
    }

    setTelemetry(t) {
      if (!t) return;
      if (typeof t.wheelLeftMms === 'number') this.telemetry.wheelLeftMms = t.wheelLeftMms;
      if (typeof t.wheelRightMms === 'number') this.telemetry.wheelRightMms = t.wheelRightMms;
      if (typeof t.bearingDeg === 'number') this.telemetry.bearingDeg = t.bearingDeg;
      if (typeof t.distanceM === 'number' && t.distanceM > 0) this.telemetry.distanceM = t.distanceM;
      if (t.imu) {
        this.telemetry.rollDeg = Number(t.imu.roll) || 0;
        this.telemetry.pitchDeg = Number(t.imu.pitch) || 0;
      }
    }

    setRoverState(state, bearingDeg) {
      this.roverState = state || 'idle';
      if (state === 'searching' || state === 'locked' || state === 'approaching' || state === 'arrived') {
        this.manualPose.active = false;
      }
      if (typeof bearingDeg === 'number') this.telemetry.bearingDeg = bearingDeg;
      if (state === 'searching') {
        this.setSpectrum('cyan');
        this.setExpand(0.65);
        this.roverConeMat.color.setHex(0x38e2ff);
        this.beaconMat.color.setHex(0x38e2ff);
      } else if (state === 'locked' || state === 'approaching') {
        this.setSpectrum('crimson');
        this.setExpand(0.82);
        this.roverConeMat.color.setHex(0xff4d5e);
        this.beaconMat.color.setHex(0xff4d5e);
      } else if (state === 'arrived') {
        this.setSpectrum('amber');
        this.setExpand(0.92);
        this.roverConeMat.color.setHex(0xffbe55);
        this.beaconMat.color.setHex(0x34d899);
        this.pulseBoost = 1.5;
      } else {
        this.setSpectrum('amber');
        this.setExpand(0.20);
        this.roverConeMat.color.setHex(0x38e2ff);
        this.beaconMat.color.setHex(0x38e2ff);
      }
    }

    triggerBurst() { this.pulseBoost = 1.4; }

    _drawFpvStandby() {
      if (!this.fpvCtx || !this.fpvCanvas) return;
      const ctx = this.fpvCtx;
      const w = this.fpvCanvas.width, h = this.fpvCanvas.height;
      ctx.clearRect(0, 0, w, h);
      const grad = ctx.createLinearGradient(0, 0, w, h);
      grad.addColorStop(0, 'rgba(6, 20, 34, 0.86)');
      grad.addColorStop(1, 'rgba(3, 10, 18, 0.92)');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = 'rgba(56, 226, 255, 0.24)';
      ctx.lineWidth = 1;
      for (let x = 32; x < w; x += 32) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
      for (let y = 32; y < h; y += 32) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
      ctx.strokeStyle = 'rgba(255, 190, 85, 0.72)';
      ctx.lineWidth = 2;
      const cx = w / 2, cy = h / 2;
      ctx.beginPath();
      ctx.arc(cx, cy, 28, 0, Math.PI * 2);
      ctx.moveTo(cx - 42, cy); ctx.lineTo(cx - 14, cy);
      ctx.moveTo(cx + 14, cy); ctx.lineTo(cx + 42, cy);
      ctx.moveTo(cx, cy - 42); ctx.lineTo(cx, cy - 14);
      ctx.moveTo(cx, cy + 14); ctx.lineTo(cx, cy + 42);
      ctx.stroke();
      ctx.fillStyle = '#38e2ff';
      ctx.font = '700 12px monospace';
      ctx.textAlign = 'center';
      ctx.fillText('PINEACAM FPV // STANDBY', cx, 28);
      ctx.fillStyle = 'rgba(255, 233, 190, 0.72)';
      ctx.font = '600 10px monospace';
      ctx.fillText('3D HOLOGRAPHIC OPTIC LINK', cx, h - 18);
      if (this.fpvTex) this.fpvTex.needsUpdate = true;
    }

    setFpvActive(active) {
      this.fpvActive = Boolean(active);
      if (!this.fpvActive) {
        this.fpvHasFrame = false;
        this._drawFpvStandby();
      }
    }

    updateFpvFrame(imgEl, sourceLabel) {
      if (!this.fpvCtx || !this.fpvCanvas || !imgEl) return;
      const ctx = this.fpvCtx;
      const w = this.fpvCanvas.width, h = this.fpvCanvas.height;
      try {
        ctx.drawImage(imgEl, 0, 0, w, h);
        // 细微星港光学准星角标（无遮挡字幕）
        ctx.strokeStyle = 'rgba(56, 226, 255, 0.85)';
        ctx.lineWidth = 2;
        const m = 10, len = 18;
        ctx.beginPath();
        ctx.moveTo(m, m + len); ctx.lineTo(m, m); ctx.lineTo(m + len, m);
        ctx.moveTo(w - m - len, m); ctx.lineTo(w - m, m); ctx.lineTo(w - m, m + len);
        ctx.moveTo(m, h - m - len); ctx.lineTo(m, h - m); ctx.lineTo(m + len, h - m);
        ctx.moveTo(w - m - len, h - m); ctx.lineTo(w - m, h - m); ctx.lineTo(w - m, h - m - len);
        ctx.stroke();
        // 中心准星十字
        ctx.strokeStyle = 'rgba(255, 190, 85, 0.55)';
        ctx.lineWidth = 1.2;
        const cx = w / 2, cy = h / 2;
        ctx.beginPath();
        ctx.moveTo(cx - 12, cy); ctx.lineTo(cx - 4, cy);
        ctx.moveTo(cx + 4, cy); ctx.lineTo(cx + 12, cy);
        ctx.moveTo(cx, cy - 12); ctx.lineTo(cx, cy - 4);
        ctx.moveTo(cx, cy + 4); ctx.lineTo(cx, cy + 12);
        ctx.stroke();
        // 右上角极小信号源指示
        if (sourceLabel) {
          ctx.fillStyle = 'rgba(3, 8, 16, 0.65)';
          ctx.fillRect(w - 118, 8, 108, 18);
          ctx.fillStyle = '#38e2ff';
          ctx.font = '700 10px monospace';
          ctx.textAlign = 'right';
          ctx.fillText(String(sourceLabel).toUpperCase(), w - 14, 21);
        }
        this.fpvActive = true;
        this.fpvHasFrame = true;
        if (this.fpvTex) this.fpvTex.needsUpdate = true;
      } catch (_) {}
    }

    applyJoystickVector(vxMps, vzRads) {
      const vx = clamp(Number(vxMps) || 0, -0.8, 0.8);
      const vz = clamp(Number(vzRads) || 0, -2.0, 2.0);
      const moving = Math.abs(vx) > 0.008 || Math.abs(vz) > 0.008;
      this.joy.vx = vx;
      this.joy.vz = vz;
      this.joy.active = moving;
      if (moving) {
        this.joy.lastTs = performance.now();
        if (!this.manualPose.active && this.roverNode) {
          this.manualPose.x = this.roverNode.position.x;
          this.manualPose.z = this.roverNode.position.z;
          this.manualPose.yaw = this.roverNode.rotation.y;
          this.manualPose.active = true;
        }
        // 即时更新左右差速轮速供上层星核与动画响应
        this.telemetry.wheelLeftMms = Math.round((vx - vz * 0.095) * 1000);
        this.telemetry.wheelRightMms = Math.round((vx + vz * 0.095) * 1000);
        this.pulseBoost = Math.max(this.pulseBoost, Math.min(0.65, (Math.abs(vx) + Math.abs(vz) * 0.3) * 0.7));
      } else {
        this.telemetry.wheelLeftMms = 0;
        this.telemetry.wheelRightMms = 0;
      }
    }

    _bindEvents() {
      this._onResize = () => {
        const w = window.innerWidth, h = window.innerHeight;
        this.camera.aspect = w / h;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(w, h, false);
        if (this.composer) this.composer.setSize(w, h);
      };
      window.addEventListener('resize', this._onResize);

      this._onVis = () => { this.hidden = document.hidden; };
      document.addEventListener('visibilitychange', this._onVis);

      this.canvas.addEventListener('pointerdown', (e) => {
        this.pointer.down = true;
        this.pointer.x = e.clientX;
        this.pointer.y = e.clientY;
      });
      window.addEventListener('pointerup', () => { this.pointer.down = false; });
      window.addEventListener('pointermove', (e) => {
        this.mouse.x = (e.clientX / window.innerWidth - 0.5) * 2;
        this.mouse.y = (e.clientY / window.innerHeight - 0.5) * 2;
        document.documentElement.style.setProperty('--ux', `${(-this.mouse.x * 10).toFixed(1)}px`);
        document.documentElement.style.setProperty('--uy', `${(-this.mouse.y * 7).toFixed(1)}px`);
        if (!this.pointer.down) return;
        const dx = e.clientX - this.pointer.x;
        const dy = e.clientY - this.pointer.y;
        this.pointer.x = e.clientX;
        this.pointer.y = e.clientY;
        if (this.viewMode === 'chase') {
          this.chaseOrbit.targetYaw -= dx * 0.008;
          this.chaseOrbit.targetPitch = clamp(this.chaseOrbit.targetPitch + dy * 0.006, -0.45, 0.95);
        } else {
          this.pointer.targetRotY += dx * 0.0055;
          this.pointer.targetRotX = clamp(this.pointer.targetRotX + dy * 0.0055, -0.75, 0.75);
        }
      });
      this.canvas.addEventListener('wheel', (e) => {
        this.zoomOffset = clamp(this.zoomOffset + e.deltaY * 0.008, -4.5, 6.0);
      }, { passive: true });
    }

    _animate() {
      if (this.disposed) return;
      requestAnimationFrame(() => this._animate());
      if (this.hidden) return;

      const dt = Math.min(this.clock.getDelta(), 0.05);
      const t = this.clock.elapsedTime;

      // 三机位丝滑飞越 + 猫猫战车特写环绕 + 鼠标三维视差
      const camK = Math.min(1, dt * 3.4);
      const mobileExtraZ = window.innerWidth < 768 ? 4.2 : 0;
      if (this.viewMode === 'chase' && this.roverNode) {
        this.chaseOrbit.yaw = lerp(this.chaseOrbit.yaw, this.chaseOrbit.targetYaw, 0.09);
        this.chaseOrbit.pitch = lerp(this.chaseOrbit.pitch, this.chaseOrbit.targetPitch, 0.09);
        const rx = this.roverNode.position.x;
        const ry = this.stageGroup.position.y + this.roverNode.position.y;
        const rz = this.roverNode.position.z;
        // 以车头朝向为基准取右前 3/4 宽幅英雄视角，同屏清晰展示猫猫战车 + 悬浮 3D 前视全息屏
        const baseHeading = -this.roverNode.rotation.y;
        const orbitAngle = baseHeading + 0.96 + this.chaseOrbit.yaw + Math.sin(t * 0.42) * 0.10;
        const orbitDist = clamp(4.85 + this.zoomOffset * 0.32 + (window.innerWidth < 768 ? 1.0 : 0), 2.5, 8.0);
        this.camTgt.set(
          rx + Math.cos(orbitAngle) * orbitDist,
          ry + 1.56 + this.chaseOrbit.pitch * 1.4,
          rz + Math.sin(orbitAngle) * orbitDist
        );
        this.lookTgt.set(rx + Math.cos(baseHeading) * 0.72, ry + 0.95, rz + Math.sin(baseHeading) * 0.72);
      }
      this.camCur.lerp(this.camTgt, camK);
      this.lookCur.lerp(this.lookTgt, camK);
      this.fovCur = lerp(this.fovCur, this.fovTgt, camK);
      if (Math.abs(this.camera.fov - this.fovCur) > 0.05) {
        this.camera.fov = this.fovCur;
        this.camera.updateProjectionMatrix();
      }

      const parallaxMul = this.viewMode === 'chase' ? 0.32 : 1.0;
      const zExtra = this.viewMode === 'chase' ? 0 : (this.zoomOffset + mobileExtraZ);
      this.camera.position.set(
        this.camCur.x + this.mouse.x * 1.15 * parallaxMul,
        this.camCur.y - this.mouse.y * 0.75 * parallaxMul,
        this.camCur.z + zExtra
      );
      this.camera.lookAt(this.lookCur.x + this.mouse.x * 0.35 * parallaxMul, this.lookCur.y - this.mouse.y * 0.25 * parallaxMul, this.lookCur.z);

      this.currentExpand = lerp(this.currentExpand, this.targetExpand, Math.min(1, dt * 3.8));
      this.pulseBoost = Math.max(0, this.pulseBoost - dt * 1.2);

      const speedNorm = clamp((Math.abs(this.telemetry.wheelLeftMms) + Math.abs(this.telemetry.wheelRightMms)) / 700, 0, 1.4);
      if (!this.pointer.down) {
        const spin = (this.roverState === 'searching' ? 0.34 : this.roverState === 'locked' ? 0.50 : 0.16) + speedNorm * 0.22;
        this.pointer.targetRotY += dt * spin;
      }
      this.pointer.rotX = lerp(this.pointer.rotX, this.pointer.targetRotX, 0.08);
      this.pointer.rotY = lerp(this.pointer.rotY, this.pointer.targetRotY, 0.08);
      this.coreRoot.rotation.set(this.pointer.rotX, this.pointer.rotY, 0);

      const br = 1 + Math.sin(t * 2.1) * 0.04 + this.pulseBoost * 0.12;
      this.heartMesh.scale.setScalar(br);
      this.crystalMesh.rotation.y += dt * 0.32;
      this.crystalEdges.rotation.y += dt * 0.32;

      const somaArr = this.somaGeo.attributes.position.array;
      for (let i = 0; i < this.neuronNodes.length; i++) {
        const nd = this.neuronNodes[i];
        const mul = 1 + this.currentExpand * (0.14 + nd.shell * 0.16) + Math.sin(t * 1.6 + i * 0.35) * 0.024;
        nd.cur.copy(nd.base).multiplyScalar(mul);
        somaArr[i * 3] = nd.cur.x; somaArr[i * 3 + 1] = nd.cur.y; somaArr[i * 3 + 2] = nd.cur.z;
      }
      this.somaGeo.attributes.position.needsUpdate = true;

      const lineArr = this.synapseLineGeo.attributes.position.array;
      for (let e = 0; e < this.edgePairs.length; e++) {
        const a = this.neuronNodes[this.edgePairs[e][0]].cur;
        const b = this.neuronNodes[this.edgePairs[e][1]].cur;
        const idx = e * 6;
        lineArr[idx] = a.x; lineArr[idx + 1] = a.y; lineArr[idx + 2] = a.z;
        lineArr[idx + 3] = b.x; lineArr[idx + 4] = b.y; lineArr[idx + 5] = b.z;
      }
      this.synapseLineGeo.attributes.position.needsUpdate = true;

      const pArr = this.pulseGeo.attributes.position.array;
      const spdMul = (this.roverState === 'searching' || this.roverState === 'locked' ? 1.85 : 1.0) + speedNorm * 0.65;
      for (let pi = 0; pi < this.pulseCount; pi++) {
        const ps = this.pulseStates[pi];
        ps.t += dt * ps.speed * spdMul;
        if (ps.t >= 1) { ps.t = 0; ps.edgeIdx = (ps.edgeIdx + 17) % Math.max(1, this.edgePairs.length); }
        const pair = this.edgePairs[ps.edgeIdx];
        if (!pair) continue;
        const a = this.neuronNodes[pair[0]].cur;
        const b = this.neuronNodes[pair[1]].cur;
        pArr[pi * 3] = lerp(a.x, b.x, ps.t);
        pArr[pi * 3 + 1] = lerp(a.y, b.y, ps.t);
        pArr[pi * 3 + 2] = lerp(a.z, b.z, ps.t);
      }
      this.pulseGeo.attributes.position.needsUpdate = true;

      for (let i = 0; i < this.cortexShells.length; i++) {
        const cs = this.cortexShells[i];
        cs.holder.position.copy(cs.dir).multiplyScalar(this.currentExpand * 1.35 + Math.sin(t * 1.4 + cs.phase) * 0.07);
      }
      for (let i = 0; i < this.astroRings.length; i++) {
        const rg = this.astroRings[i];
        rg.rotation.z += dt * rg.userData.spd * (1 + this.currentExpand * 0.8 + speedNorm * 0.8);
      }

      // 下层 3D 孪生战车真实空间位移与转向动画（支持虚拟比例手柄实时遥感驱动 + 自主追踪模式）
      const scanActive = this.roverState === 'searching' || this.roverState === 'locked' || this.roverState === 'approaching';
      this.radarSweepMat.opacity = lerp(this.radarSweepMat.opacity, scanActive ? 0.16 : 0.0, 0.08);
      this.radarSweep.rotation.z -= dt * (this.roverState === 'searching' ? 2.2 : 1.0);

      const joyFresh = this.joy.active && (performance.now() - this.joy.lastTs < 950);
      if (joyFresh) {
        this.manualPose.yaw += this.joy.vz * dt * 1.35;
        const step = this.joy.vx * dt * 4.2;
        this.manualPose.x = clamp(this.manualPose.x + Math.cos(this.manualPose.yaw) * step, -6.8, 6.8);
        this.manualPose.z = clamp(this.manualPose.z - Math.sin(this.manualPose.yaw) * step, -6.4, 6.4);
      }

      if (this.manualPose.active) {
        this.roverNode.position.x = lerp(this.roverNode.position.x, this.manualPose.x, 0.18);
        this.roverNode.position.z = lerp(this.roverNode.position.z, this.manualPose.z, 0.18);
        this.roverNode.rotation.y = lerp(this.roverNode.rotation.y, this.manualPose.yaw, 0.22);
      } else {
        const distNorm = clamp((3.4 - clamp(this.telemetry.distanceM, 0.45, 3.4)) / 2.95, 0, 1);
        const startX = -2.8, startZ = 1.75;
        const endX = 0.65, endZ = 0.05;
        const parkedAtStart = this.roverState === 'idle' || this.roverState === 'stopped';
        const wantX = parkedAtStart ? startX : lerp(startX, endX, distNorm);
        const wantZ = parkedAtStart ? startZ : lerp(startZ, endZ, distNorm);
        this.roverNode.position.x = lerp(this.roverNode.position.x, wantX, 0.08);
        this.roverNode.position.z = lerp(this.roverNode.position.z, wantZ, 0.08);

        const targetAngle = Math.atan2(-(this.targetBeacon.position.z - this.roverNode.position.z), this.targetBeacon.position.x - this.roverNode.position.x);
        if (this.roverState === 'searching') {
          this.roverNode.rotation.y += dt * 1.8;
        } else {
          this.roverNode.rotation.y = lerp(this.roverNode.rotation.y, targetAngle, 0.1);
        }
      }

      if (joyFresh) {
        const rightSpd = (this.joy.vx + this.joy.vz * 0.16) * 14.0;
        const leftSpd = (this.joy.vx - this.joy.vz * 0.16) * 14.0;
        this.roverWheels.forEach((w, idx) => {
          w.rotation.z -= dt * (idx < 2 ? rightSpd : leftSpd);
        });
      } else {
        const wheelSpin = (this.roverState === 'searching' || this.roverState === 'locked' || this.roverState === 'approaching') ? 4.2 : 0;
        this.roverWheels.forEach((w) => { w.rotation.z -= dt * wheelSpin; });
      }

      // 3D 前视全息屏呼吸与激活亮度过渡
      if (this.fpvMat) {
        const wantOp = (this.fpvActive && this.fpvHasFrame) ? 0.94 : (this.fpvActive ? 0.48 : 0.20);
        this.fpvMat.opacity = lerp(this.fpvMat.opacity, wantOp, 0.12);
      }
      if (this.fpvFrameMat) {
        this.fpvFrameMat.opacity = lerp(this.fpvFrameMat.opacity, this.fpvHasFrame ? 0.92 : 0.40, 0.12);
      }
      if (this.fpvRayMat) {
        this.fpvRayMat.opacity = lerp(this.fpvRayMat.opacity, this.fpvHasFrame ? 0.34 : 0.12, 0.12);
      }
      if (this.fpvGroup) {
        this.fpvGroup.position.y = 1.24 + Math.sin(t * 2.2) * 0.025;
      }

      if (this.catHead) {
        this.catHead.position.y = 0.68 + Math.sin(t * 2.6) * 0.018;
        const steerLook = joyFresh ? clamp(this.joy.vz * 0.26, -0.38, 0.38) : Math.sin(t * 1.35) * (this.roverState === 'searching' ? 0.26 : 0.11);
        this.catHead.rotation.y = lerp(this.catHead.rotation.y, steerLook, 0.16);
        this.catHead.rotation.z = Math.sin(t * 1.9) * 0.04;
      }
      if (this.catHalo) {
        this.catHalo.position.y = 0.61 + Math.sin(t * 3.1) * 0.028;
        this.catHalo.rotation.z += dt * 0.75;
      }
      if (this.beaconStarCore) {
        this.beaconStarCore.rotation.y += dt * 0.85;
        this.beaconStarCore.rotation.x = Math.sin(t * 1.2) * 0.32;
        this.beaconStarCore.position.y = 1.05 + Math.sin(t * 2.4) * 0.12;
      }
      this.beaconRing.scale.setScalar(1 + Math.sin(t * 3.8) * 0.10);

      // 更新神经脐带光束顶点（上连主核，下连移动中的 3D 猫猫战车）
      const uArr = this.umbilicalGeo.attributes.position.array;
      uArr[0] = 0; uArr[1] = 0.85; uArr[2] = 0;
      uArr[3] = this.roverNode.position.x;
      uArr[4] = -3.75 + 1.55;
      uArr[5] = this.roverNode.position.z;
      this.umbilicalGeo.attributes.position.needsUpdate = true;

      if (this.composer) this.composer.render();
      else this.renderer.render(this.scene, this.camera);
    }

    dispose() {
      this.disposed = true;
      window.removeEventListener('resize', this._onResize);
      document.removeEventListener('visibilitychange', this._onVis);
      this.renderer.dispose();
    }
  }

  root.JarvisBountyCore = JarvisBountyCore;
})(window);
