import { createCn } from 'cn/config'

// 登记 styles/index.css 里自定义的字号名，否则 cn 会把它们当成颜色类合并掉。
export const cn = createCn({
  extend: {
    classGroups: {
      'font-size': [
        {
          text: [
            'label-sm', 'label', 'aux', 'body', 'point', 'lead', 'name', 'card', 'num', 'section',
            'summary', 'score-sm', 'score', 'map-name-sm', 'map-name', 'intro', 'hero-zh', 'hero-en', 'map', 'map-site',
          ],
        },
      ],
    },
  },
})
