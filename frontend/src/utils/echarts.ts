import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
  DatasetComponent,
  MarkLineComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import type { EChartsOption } from 'echarts'

echarts.use([
  BarChart,
  LineChart,
  PieChart,
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
  DatasetComponent,
  MarkLineComponent,
  CanvasRenderer,
])

export { echarts }
export type { EChartsOption }

/** 统一图表主题色，保证各页面视觉一致 */
export const CHART_COLORS = ['#0f7b6c', '#f0a232', '#2f6fb0', '#8f6ed5', '#cf4237', '#5aa469', '#9aa7a2']

export const baseTextStyle = {
  fontFamily: "'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif",
  color: '#47554f',
}

export interface ChartTheme {
  text: string
  muted: string
  axisLine: string
  splitLine: string
  tooltipBg: string
  tooltipBorder: string
  tooltipText: string
  tooltipShadow: string
}

const LIGHT_TEXT_COLORS = new Set([
  '#47554f',
  '#7a8a84',
  '#607b70',
  '#657b70',
  '#6f8b7e',
  '#74877e',
  '#536d61',
  '#173d2e',
  '#102a20',
  '#1d3e32',
  '#194b38',
  '#123b2f',
  '#8a9e94',
  '#9aaba3',
  '#91a49a',
  '#98a79f',
  '#7b8b86',
])

export function getChartTheme(isDark: boolean): ChartTheme {
  return isDark
    ? {
        text: '#dff3ee',
        muted: '#9dbfb8',
        axisLine: 'rgba(255, 255, 255, 0.22)',
        splitLine: 'rgba(255, 255, 255, 0.09)',
        tooltipBg: 'rgba(10, 34, 36, 0.96)',
        tooltipBorder: 'rgba(46, 230, 197, 0.32)',
        tooltipText: '#e8faf6',
        tooltipShadow: '0 14px 36px rgba(0, 0, 0, 0.45)',
      }
    : {
        text: '#47554f',
        muted: '#7a8a84',
        axisLine: '#e3eae7',
        splitLine: '#eef2f0',
        tooltipBg: 'rgba(255, 255, 255, 0.98)',
        tooltipBorder: '#e3eae7',
        tooltipText: '#16211e',
        tooltipShadow: '0 10px 28px rgba(22, 33, 30, 0.12)',
      }
}

function cloneChartValue<T>(value: T, seen = new WeakMap<object, unknown>()): T {
  if (value === null || typeof value !== 'object') return value
  if (seen.has(value as object)) return seen.get(value as object) as T
  if (Array.isArray(value)) {
    const copy: unknown[] = []
    seen.set(value as object, copy)
    for (const item of value) copy.push(cloneChartValue(item, seen))
    return copy as T
  }
  const prototype = Object.getPrototypeOf(value)
  if (prototype !== Object.prototype && prototype !== null) return value
  const copy: Record<string, unknown> = {}
  seen.set(value as object, copy)
  for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
    copy[key] = cloneChartValue(item, seen)
  }
  return copy as T
}

function isDarkLabelColor(color: string): boolean {
  const value = color.trim().toLowerCase()
  let r = 0
  let g = 0
  let b = 0
  if (value.startsWith('#')) {
    const hex = value.slice(1)
    const full = hex.length === 3
      ? hex.split('').map((char) => char + char).join('')
      : hex.slice(0, 6)
    if (full.length !== 6 || !/^[0-9a-f]{6}$/.test(full)) return false
    r = Number.parseInt(full.slice(0, 2), 16)
    g = Number.parseInt(full.slice(2, 4), 16)
    b = Number.parseInt(full.slice(4, 6), 16)
  } else {
    const match = value.match(/rgba?\(([^)]+)\)/)
    if (!match) return false
    const parts = match[1].split(',').map((part) => Number.parseFloat(part.trim()))
    if (parts.length < 3 || parts.some((part) => Number.isNaN(part))) return false
    ;[r, g, b] = parts
  }
  const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
  return luminance < 0.55
}

function paintChartNode(node: unknown, theme: ChartTheme, isDark: boolean): void {
  if (!node || typeof node !== 'object') return
  if (Array.isArray(node)) {
    for (const item of node) paintChartNode(item, theme, isDark)
    return
  }
  const record = node as Record<string, any>

  if (record.textStyle && typeof record.textStyle === 'object') {
    record.textStyle.color = theme.text
  }
  if (record.axisLabel && typeof record.axisLabel === 'object') {
    record.axisLabel.color = theme.muted
  }
  if (record.nameTextStyle && typeof record.nameTextStyle === 'object') {
    record.nameTextStyle.color = theme.muted
  }
  if (record.titleTextStyle && typeof record.titleTextStyle === 'object') {
    record.titleTextStyle.color = theme.text
  }
  for (const axisKey of ['axisLine', 'axisTick', 'splitLine', 'minorSplitLine']) {
    const axis = record[axisKey]
    if (axis && typeof axis === 'object') {
      if (!axis.lineStyle || typeof axis.lineStyle !== 'object') axis.lineStyle = {}
      axis.lineStyle.color = axisKey === 'splitLine' || axisKey === 'minorSplitLine'
        ? theme.splitLine
        : theme.axisLine
    }
  }
  if (record.label && typeof record.label === 'object') {
    const labelColor = record.label.color
    if (
      !isDark ||
      typeof labelColor !== 'string' ||
      LIGHT_TEXT_COLORS.has(labelColor.toLowerCase()) ||
      isDarkLabelColor(labelColor)
    ) {
      record.label.color = theme.text
    }
  }
  if (record.legend && typeof record.legend === 'object') {
    if (!record.legend.textStyle || typeof record.legend.textStyle !== 'object') {
      record.legend.textStyle = {}
    }
    record.legend.textStyle.color = theme.text
  }
  if (record.title && typeof record.title === 'object') {
    if (!record.title.textStyle || typeof record.title.textStyle !== 'object') {
      record.title.textStyle = {}
    }
    record.title.textStyle.color = theme.text
  }
  if (record.tooltip && typeof record.tooltip === 'object') {
    record.tooltip.backgroundColor = theme.tooltipBg
    record.tooltip.borderColor = theme.tooltipBorder
    record.tooltip.borderWidth = 1
    record.tooltip.textStyle = { ...(record.tooltip.textStyle || {}), color: theme.tooltipText }
    record.tooltip.extraCssText = [
      record.tooltip.extraCssText,
      `box-shadow: ${theme.tooltipShadow};`,
      'backdrop-filter: blur(12px);',
    ]
      .filter(Boolean)
      .join(' ')
    if (record.tooltip.axisPointer && typeof record.tooltip.axisPointer === 'object') {
      const pointer = record.tooltip.axisPointer
      if (pointer.lineStyle && typeof pointer.lineStyle === 'object') {
        pointer.lineStyle.color = theme.axisLine
      }
      if (pointer.crossStyle && typeof pointer.crossStyle === 'object') {
        pointer.crossStyle.color = theme.axisLine
      }
    }
  }
  if (record.visualMap && typeof record.visualMap === 'object') {
    const maps = Array.isArray(record.visualMap) ? record.visualMap : [record.visualMap]
    for (const map of maps) {
      if (map && typeof map === 'object') {
        if (!map.textStyle || typeof map.textStyle !== 'object') map.textStyle = {}
        map.textStyle.color = theme.muted
      }
    }
  }
  if (record.dataZoom && typeof record.dataZoom === 'object') {
    const zooms = Array.isArray(record.dataZoom) ? record.dataZoom : [record.dataZoom]
    for (const zoom of zooms) {
      if (zoom && typeof zoom === 'object') {
        if (!zoom.textStyle || typeof zoom.textStyle !== 'object') zoom.textStyle = {}
        zoom.textStyle.color = theme.muted
      }
    }
  }

  for (const [key, value] of Object.entries(record)) {
    if (key === 'formatter' || key === 'value') continue
    if (key === 'data') {
      // 饼图/柱状图常在 data 项内单独设置 label.color，不能整段跳过。
      if (Array.isArray(value)) {
        for (const item of value) {
          if (item && typeof item === 'object') paintChartNode(item, theme, isDark)
        }
      }
      continue
    }
    if (value && typeof value === 'object') paintChartNode(value, theme, isDark)
  }
}

/** 在图表渲染前统一注入暗色/亮色坐标轴、图例、提示框配色。 */
export function applyEchartsTheme<T extends EChartsOption>(option: T, isDark: boolean): T {
  const theme = getChartTheme(isDark)
  const cloned = cloneChartValue(option)
  const options = Array.isArray(cloned) ? cloned : [cloned]
  for (const item of options) {
    if (!item || typeof item !== 'object') continue
    const record = item as Record<string, unknown>
    record.backgroundColor = 'transparent'
    record.textStyle = {
      ...((record.textStyle as Record<string, unknown>) || {}),
      fontFamily: "'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif",
      color: theme.text,
    }
    paintChartNode(record, theme, isDark)
  }
  return cloned
}
