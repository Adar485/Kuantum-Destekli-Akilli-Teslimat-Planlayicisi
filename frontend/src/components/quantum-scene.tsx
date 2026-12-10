'use client';

import {
  Component,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import * as THREE from 'three';

const INDIGO = '#4f46e5';
const PINK = '#ec4899';
function subscribePreferences(callback: () => void) {
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const desktop = window.matchMedia('(min-width: 761px)');
  motion.addEventListener('change', callback);
  desktop.addEventListener('change', callback);
  document.addEventListener('visibilitychange', callback);
  return () => {
    motion.removeEventListener('change', callback);
    desktop.removeEventListener('change', callback);
    document.removeEventListener('visibilitychange', callback);
  };
}

export function QuantumSceneFallback() {
  return (
    <div className="quantum-scene-fallback" aria-hidden="true">
      <svg viewBox="0 0 520 360" fill="none">
        <g transform="translate(260 180)" stroke="#4f46e5">
          <ellipse rx="191" ry="71" transform="rotate(-28)" opacity=".35" />
          <ellipse rx="177" ry="77" transform="rotate(39)" opacity=".25" />
          <ellipse rx="164" ry="81" transform="rotate(89)" opacity=".22" />
          <path d="M0-91 86-29 53 74H-53L-86-29Z M0-91 53 74-86-29H86L-53 74Z" opacity=".6" />
          <path
            d="M0-46 44-14 27 37H-27L-44-14Z M0-46 27 37-44-14H44L-27 37Z"
            stroke="#ec4899"
            opacity=".75"
          />
          <g fill="#4f46e5" stroke="none">
            <circle cy="-91" r="4" />
            <circle cx="86" cy="-29" r="4" />
            <circle cx="53" cy="74" r="4" />
            <circle cx="-53" cy="74" r="4" />
            <circle cx="-86" cy="-29" r="4" />
          </g>
          <circle cx="167" cy="-70" r="5" fill="#ec4899" stroke="none" />
          <circle cx="-115" cy="-100" r="3" fill="#a5b4fc" stroke="none" />
        </g>
      </svg>
    </div>
  );
}

class SceneBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? <QuantumSceneFallback /> : this.props.children;
  }
}

const pointVertex = `
  uniform float uTime;
  uniform float uWave;
  uniform float uViewport;
  attribute float aSeed;
  varying float vGlow;
  void main() {
    float wave = max(0.0, 1.0 - abs(length(position.xy) - uWave * 3.8) * 3.0);
    vec3 p = position * (1.0 + sin(uTime * .7 + aSeed * 15.0) * .008 + wave * .075);
    vec4 mv = modelViewMatrix * vec4(p, 1.0);
    vGlow = .5 + .5 * sin(aSeed * 29.0 + uTime * .8);
    gl_PointSize = (2.1 + vGlow * 1.7 + wave * 4.0) * uViewport / max(2.0, -mv.z);
    gl_Position = projectionMatrix * mv;
  }
`;
const pointFragment = `
  varying float vGlow;
  void main() {
    float d = length(gl_PointCoord - .5);
    if (d > .5) discard;
    vec3 ink = mix(vec3(.25, .21, .73), vec3(.64, .34, .83), vGlow);
    gl_FragColor = vec4(ink, (1.0 - smoothstep(.12, .5, d)) * (.48 + vGlow * .52));
  }
`;

function Interaction({ animate }: { animate: boolean }) {
  const { camera, gl, invalidate } = useThree();
  const controls = useRef<OrbitControls | null>(null);
  useEffect(() => {
    const orbit = new OrbitControls(camera, gl.domElement);
    orbit.enableDamping = true;
    orbit.dampingFactor = 0.065;
    orbit.enablePan = false;
    orbit.enableZoom = false;
    orbit.rotateSpeed = 0.65;
    orbit.minPolarAngle = 0.3;
    orbit.maxPolarAngle = Math.PI - 0.3;
    const redraw = () => invalidate();
    orbit.addEventListener('change', redraw);
    const container = gl.domElement.closest('.quantum-visual');
    const keyboard = (event: Event) => {
      const key = (event as KeyboardEvent).key;
      if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(key)) return;
      event.preventDefault();
      const axis =
        key === 'ArrowUp' || key === 'ArrowDown'
          ? new THREE.Vector3(1, 0, 0)
          : new THREE.Vector3(0, 1, 0);
      camera.position.applyAxisAngle(axis, key === 'ArrowLeft' || key === 'ArrowUp' ? -0.15 : 0.15);
      orbit.update();
      invalidate();
    };
    container?.addEventListener('keydown', keyboard);
    controls.current = orbit;
    return () => {
      orbit.removeEventListener('change', redraw);
      container?.removeEventListener('keydown', keyboard);
      orbit.dispose();
      controls.current = null;
    };
  }, [camera, gl, invalidate]);
  useFrame((_, delta) => {
    if (!controls.current) return;
    controls.current.autoRotate = animate;
    controls.current.autoRotateSpeed = 0.28;
    controls.current.update(Math.min(delta, 0.05));
  });
  return null;
}

function Network({ animate, signal }: { animate: boolean; signal: React.RefObject<number> }) {
  const points = useRef<THREE.ShaderMaterial>(null);
  const halo = useRef<THREE.Mesh>(null);
  const packets = useRef<(THREE.Mesh | null)[]>([]);
  const time = useRef(0),
    lastSignal = useRef(0),
    wave = useRef(10);
  const { size } = useThree();
  const geometry = useMemo(() => {
    const positions = new Float32Array(2400 * 3),
      seeds = new Float32Array(2400);
    for (let i = 0; i < 2400; i++) {
      const y = 1 - (i / 2399) * 2,
        radius = Math.sqrt(1 - y * y),
        angle = i * Math.PI * (3 - Math.sqrt(5));
      positions.set(
        [Math.cos(angle) * radius * 1.5, y * 1.5, Math.sin(angle) * radius * 1.5],
        i * 3,
      );
      seeds[i] = i / 2400;
    }
    const locations = Array.from({ length: 12 }, (_, i) =>
      new THREE.Vector3().setFromSphericalCoords(1.53, 0.45 + ((i * 0.73) % 2.2), i * 2.4),
    );
    const routes = locations.slice(0, 8).map((start, i) => {
      const end = locations[(i + 4) % locations.length];
      return new THREE.CatmullRomCurve3(
        Array.from({ length: 49 }, (_, step) => {
          const t = step / 48;
          return start
            .clone()
            .lerp(end, t)
            .normalize()
            .multiplyScalar(1.53 + Math.sin(t * Math.PI) * (0.25 + (i % 3) * 0.1));
        }),
      );
    });
    return { positions, seeds, locations, routes };
  }, []);
  const uniforms = useMemo(
    () => ({ uTime: { value: 0 }, uWave: { value: 10 }, uViewport: { value: 4 } }),
    [],
  );
  useFrame((_, delta) => {
    const step = Math.min(delta, 0.05);
    if (animate) time.current += step;
    if (lastSignal.current !== signal.current) {
      lastSignal.current = signal.current;
      wave.current = 0;
    }
    if (wave.current < 2) wave.current += step * 0.65;
    if (points.current) {
      points.current.uniforms.uTime.value = time.current;
      points.current.uniforms.uWave.value = wave.current;
      points.current.uniforms.uViewport.value = Math.min(size.height / 115, 5);
    }
    if (halo.current) {
      halo.current.scale.setScalar(1 + Math.min(wave.current, 2) * 0.55);
      (halo.current.material as THREE.MeshBasicMaterial).opacity =
        wave.current < 1 ? (1 - wave.current) * 0.4 : 0;
    }
    packets.current.forEach((packet, i) => {
      if (packet)
        packet.position.copy(geometry.routes[i].getPoint((time.current * 0.055 + i * 0.16) % 1));
    });
  });
  return (
    <group rotation={[0.15, -0.4, -0.15]}>
      <mesh>
        <sphereGeometry args={[1.47, 48, 32]} />
        <meshPhysicalMaterial
          color="#b9bcf5"
          roughness={0.32}
          metalness={0.16}
          transparent
          opacity={0.14}
          depthWrite={false}
        />
      </mesh>
      <points>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[geometry.positions, 3]} />
          <bufferAttribute attach="attributes-aSeed" args={[geometry.seeds, 1]} />
        </bufferGeometry>
        <shaderMaterial
          ref={points}
          vertexShader={pointVertex}
          fragmentShader={pointFragment}
          uniforms={uniforms}
          transparent
          depthWrite={false}
        />
      </points>
      {geometry.routes.map((curve, i) => (
        <group key={i}>
          <mesh>
            <tubeGeometry args={[curve, 64, i % 3 === 0 ? 0.009 : 0.005, 5, false]} />
            <meshBasicMaterial color={i % 3 === 0 ? PINK : INDIGO} transparent opacity={0.65} />
          </mesh>
          <mesh
            ref={(node) => {
              packets.current[i] = node;
            }}
            position={curve.getPoint(i * 0.12)}
          >
            <sphereGeometry args={[0.033, 12, 12]} />
            <meshBasicMaterial color={i % 3 === 0 ? '#be185d' : '#3730a3'} />
          </mesh>
        </group>
      ))}
      {geometry.locations.map((position, i) => (
        <group key={i} position={position}>
          <mesh>
            <sphereGeometry args={[0.048, 16, 16]} />
            <meshStandardMaterial
              color={i % 3 === 0 ? '#f472b6' : '#6366f1'}
              metalness={0.5}
              roughness={0.22}
            />
          </mesh>
          <mesh>
            <sphereGeometry args={[0.09, 12, 12]} />
            <meshBasicMaterial color={INDIGO} transparent opacity={0.1} depthWrite={false} />
          </mesh>
        </group>
      ))}
      <group rotation={[1.1, 0.3, -0.35]}>
        <mesh>
          <torusGeometry args={[1.98, 0.007, 5, 192]} />
          <meshBasicMaterial color={PINK} transparent opacity={0.65} />
        </mesh>
        <mesh rotation={[0, 0.18, 0]}>
          <torusGeometry args={[2.08, 0.003, 4, 192]} />
          <meshBasicMaterial color={INDIGO} transparent opacity={0.35} />
        </mesh>
      </group>
      <mesh ref={halo} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.5, 0.012, 6, 128]} />
        <meshBasicMaterial color={PINK} transparent opacity={0} depthWrite={false} />
      </mesh>
    </group>
  );
}

export default function QuantumScene() {
  const host = useRef<HTMLDivElement>(null);
  const [inView, setInView] = useState(true);
  const signal = useRef(0),
    pointerStart = useRef({ x: 0, y: 0 });
  const reducedMotion = useSyncExternalStore(
    subscribePreferences,
    () => window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    () => true,
  );
  const desktop = useSyncExternalStore(
    subscribePreferences,
    () => window.matchMedia('(min-width: 761px)').matches,
    () => false,
  );
  const visible = useSyncExternalStore(
    subscribePreferences,
    () => !document.hidden,
    () => false,
  );
  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const observer = new IntersectionObserver(([entry]) => setInView(entry.isIntersecting));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const animate = !reducedMotion && visible && inView;
  return (
    <div
      className="quantum-visual"
      ref={host}
      tabIndex={desktop ? 0 : undefined}
      role="group"
      aria-label="Etkileşimli kuantum küresi. Sürükleyerek veya ok tuşlarıyla döndürün. Tıklayarak veya Enter ile dalga oluşturun."
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          signal.current += 1;
        }
      }}
      onPointerDown={(event) => {
        pointerStart.current = { x: event.clientX, y: event.clientY };
      }}
      onPointerUp={(event) => {
        if (
          Math.hypot(
            event.clientX - pointerStart.current.x,
            event.clientY - pointerStart.current.y,
          ) < 6
        )
          signal.current += 1;
      }}
    >
      <div className="quantum-visual-glow" aria-hidden="true" />
      <div className="quantum-scene">
        {desktop ? (
          <SceneBoundary>
            <Canvas
              camera={{ position: [0, 0.1, 5.8], fov: 43 }}
              dpr={[1, 1.5]}
              frameloop={visible && inView ? 'always' : 'never'}
              gl={{ alpha: true, antialias: true, powerPreference: 'low-power' }}
              fallback={<QuantumSceneFallback />}
            >
              <ambientLight intensity={2} />
              <directionalLight position={[3, 4, 5]} intensity={3} color="#f5e9ff" />
              <Network animate={animate} signal={signal} />
              <Interaction animate={animate} />
            </Canvas>
          </SceneBoundary>
        ) : (
          <QuantumSceneFallback />
        )}
      </div>
    </div>
  );
}
