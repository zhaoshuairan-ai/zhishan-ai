const ESCAPE_MAP: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => ESCAPE_MAP[char] || char)
}

/**
 * 最小化 Markdown 渲染器。
 *
 * 只接受 AI 回答里常用的 **加粗**、段落、换行、标题、无序列表和有序列表；
 * 输入会先整体做 HTML 转义，再生成受控标签，因此不会执行原始 HTML。
 */
function renderInline(value: string): string {
  return value
    .replace(/\*\*([\s\S]+?)\*\*/g, '<strong>$1</strong>')
    .replace(/__([\s\S]+?)__/g, '<strong>$1</strong>')
}

export function renderMarkdown(source: string): string {
  if (!source) return ''

  const lines = escapeHtml(source.replace(/\r\n?/g, '\n')).split('\n')
  const blocks: string[] = []
  let paragraph: string[] = []
  let listType: 'ul' | 'ol' | null = null
  let listItems: string[] = []

  const flushParagraph = () => {
    if (!paragraph.length) return
    // 先按整段做行内解析，再还原换行；这样 **加粗** 跨行时也不会露出星号。
    blocks.push(`<p>${renderInline(paragraph.join('\n')).replace(/\n/g, '<br>')}</p>`)
    paragraph = []
  }

  const flushList = () => {
    if (!listItems.length) return
    const tag = listType || 'ul'
    blocks.push(`<${tag}>${listItems.map((item) => `<li>${renderInline(item)}</li>`).join('')}</${tag}>`)
    listItems = []
    listType = null
  }

  for (const rawLine of lines) {
    const line = rawLine.trimEnd()

    if (!line.trim()) {
      flushParagraph()
      flushList()
      continue
    }

    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/)
    if (heading) {
      flushParagraph()
      flushList()
      const level = heading[1].length
      blocks.push(`<h${level}>${renderInline(heading[2])}</h${level}>`)
      continue
    }

    const unorderedItem = line.match(/^\s{0,3}[-*+]\s+(.+)$/)
    if (unorderedItem) {
      flushParagraph()
      if (listType && listType !== 'ul') flushList()
      listType = 'ul'
      listItems.push(unorderedItem[1])
      continue
    }

    const orderedItem = line.match(/^\s{0,3}\d{1,3}[.)]\s+(.+)$/)
    if (orderedItem) {
      flushParagraph()
      if (listType && listType !== 'ol') flushList()
      listType = 'ol'
      listItems.push(orderedItem[1])
      continue
    }

    flushList()
    paragraph.push(line.trim())
  }

  flushParagraph()
  flushList()
  return blocks.join('')
}
