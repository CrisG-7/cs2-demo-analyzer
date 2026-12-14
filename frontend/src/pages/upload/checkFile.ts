// 上传前在浏览器里先检查，不合适的文件马上提示，不用传完才知道。
// 返回错误代码（翻译文件 error.* 里的条目），没有问题返回 null。

export const MAX_BYTES = 600 * 1024 * 1024
const ARCHIVE = /\.(zip|rar|7z|gz|bz2|zst)$/i
const DEMO = /\.dem$/i
// CS2 demo 的前 8 个字节
const MAGIC = 'PBDEMS2\0'

export type FileError = 'several_files' | 'archive' | 'not_a_demo' | 'file_too_large'

export async function checkFiles(files: readonly File[]): Promise<FileError | null> {
  if (files.length > 1) return 'several_files'
  const [file] = files
  if (ARCHIVE.test(file.name)) return 'archive'
  if (!DEMO.test(file.name)) return 'not_a_demo'
  if (file.size > MAX_BYTES) return 'file_too_large'
  try {
    const head = await file.slice(0, MAGIC.length).arrayBuffer()
    return new TextDecoder().decode(head) === MAGIC ? null : 'not_a_demo'
  } catch {
    // 读不了，例如拖进来的是文件夹
    return 'not_a_demo'
  }
}
