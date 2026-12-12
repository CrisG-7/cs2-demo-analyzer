// 上传前的检查：选错文件时马上说明原因。运行：node --test
import assert from 'node:assert/strict'
import test from 'node:test'

import { MAX_BYTES, checkFiles } from '../src/pages/upload/checkFile.ts'

const MAGIC = 'PBDEMS2\0'
const file = (name, content = `${MAGIC}...`) => new File([content], name)
// 不真的占 600MB 内存，只改大小
const sized = (size) => Object.defineProperty(file('big.dem'), 'size', { value: size })

const cases = [
  ['正常的 demo', [file('12.10_dust2.dem')], null],
  ['扩展名大写', [file('A.DEM')], null],
  ['刚好 600MB', [sized(MAX_BYTES)], null],
  ['超过 600MB', [sized(MAX_BYTES + 1)], 'file_too_large'],
  ...['zip', 'rar', '7z', 'gz', 'bz2', 'zst', 'ZIP'].map((ext) => [`压缩包 .${ext}`, [file(`a.dem.${ext}`)], 'archive']),
  ['超过 600MB 的压缩包先提示解压', [Object.defineProperty(file('a.zip'), 'size', { value: MAX_BYTES + 1 })], 'archive'],
  ['一次两个文件', [file('a.dem'), file('b.dem')], 'several_files'],
  ['其他类型的文件', [file('notes.txt')], 'not_a_demo'],
  ['没有扩展名', [file('dem')], 'not_a_demo'],
  ['扩展名对，内容不是 demo', [file('a.dem', 'HL2DEMO\0...')], 'not_a_demo'],
  ['空文件', [file('a.dem', '')], 'not_a_demo'],
]

for (const [name, files, expected] of cases) {
  test(name, async () => assert.equal(await checkFiles(files), expected))
}
