import { errorCode } from '@/lib/api'

export type UploadResult = { id: string } | { error: 'not_a_demo' | 'file_too_large' | 'upload_interrupted' }

// 上传一个文件。fetch 还不能在所有浏览器里报告上传进度，所以用 XMLHttpRequest。
export function uploadDemo(file: File, onProgress: (sentBytes: number) => void) {
  const xhr = new XMLHttpRequest()
  const result = new Promise<UploadResult>((resolve) => {
    xhr.upload.onprogress = (event) => onProgress(Math.min(event.loaded, file.size))
    xhr.onload = () => {
      const body = xhr.response as { id?: string } | null
      const code = errorCode(body)
      if (xhr.status === 201 && body?.id) resolve({ id: body.id })
      else resolve({ error: code === 'not_a_demo' || code === 'file_too_large' ? code : 'upload_interrupted' })
    }
    xhr.onerror = () => resolve({ error: 'upload_interrupted' })
  })
  xhr.open('POST', '/api/matches')
  xhr.responseType = 'json'
  xhr.setRequestHeader('Content-Type', 'application/octet-stream')
  // 请求头只能放英文字符，中文文件名先编码
  xhr.setRequestHeader('X-Filename', encodeURIComponent(file.name))
  xhr.send(file)
  return { result, cancel: () => xhr.abort() }
}
