# PDF 字体

`JuniorSans-Regular.ttf` 用于在线出图，基于 Google Fonts 官方仓库的 Noto Sans SC 可变字体生成，固定为 400 字重，保留基本中日韩字符、拉丁字母与常用符号。PDF 会进一步按实际使用的文字嵌入子集；网页无需下载此字体。

字体遵循随附 `OFL.txt`，修改后的字体名称为 Junior Sans。上游文件：`https://github.com/google/fonts/blob/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf`，本次源文件 SHA256：`a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`。

维护者重新生成：`uv run --extra dev --extra public --with fonttools python scripts/prepare_pdf_font.py`。正常构建不需要重新下载或生成字体。
