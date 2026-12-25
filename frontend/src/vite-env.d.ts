/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<{}, {}, any>
  export default component
}

interface ImportMetaEnv {
  /** 后端 API 前缀，默认 /api；跨域部署时填完整地址，如 https://api.example.com/api */
  readonly VITE_API_BASE_URL?: string
  /** 是否注册 Service Worker（PWA） */
  readonly VITE_ENABLE_PWA?: string
  /** 前端站点名称 */
  readonly VITE_APP_TITLE?: string
  /** 高德 Web端(JS API) Key（JS API 2.0 地图 / 周边搜索 / 路线） */
  readonly VITE_AMAP_KEY?: string
  /** 高德 Web服务 Key（天气等 REST 接口，可选；缺省回退 VITE_AMAP_KEY） */
  readonly VITE_AMAP_REST_KEY?: string
  /** 高德 JS API 安全密钥（若控制台为 Key 开启了安全密钥校验） */
  readonly VITE_AMAP_SECURITY_CODE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
