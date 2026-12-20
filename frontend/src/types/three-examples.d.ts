declare module 'three/examples/jsm/loaders/GLTFLoader.js' {
  import type { Loader, LoadingManager } from 'three'

  export interface GLTF {
    scene: import('three').Object3D
    scenes: import('three').Object3D[]
    animations: import('three').AnimationClip[]
    cameras: import('three').Camera[]
    asset: Record<string, unknown>
    parser: unknown
    userData: Record<string, unknown>
  }

  export class GLTFLoader extends Loader {
    constructor(manager?: LoadingManager)
    load(
      url: string,
      onLoad: (gltf: GLTF) => void,
      onProgress?: (event: ProgressEvent) => void,
      onError?: (error: unknown) => void,
    ): void
    loadAsync(url: string, onProgress?: (event: ProgressEvent) => void): Promise<GLTF>
    parse(
      data: ArrayBuffer | string,
      path: string,
      onLoad: (gltf: GLTF) => void,
      onError?: (error: unknown) => void,
    ): void
  }
}
