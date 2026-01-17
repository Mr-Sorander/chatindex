# FastAPI Chat Bot

基于 FastAPI + HTML + JS 的聊天机器人交互页面。

## 安装依赖

```bash
pip install -r requirements.txt
```

## 运行项目

```bash
python main.py
```

访问 http://localhost:9527 即可使用聊天界面。

loacalhost可以换成虚拟机的host

项目结构
chatindex/
├── main.py              # FastAPI 主应用文件
├── requirements.txt     # 项目依赖
├── README.md            # 项目说明文档
├── templates/
│   └── index.html       # 聊天界面 HTML
└── static/
    ├── css/
    │   └── style.css    # 聊天界面样式
    └── js/
        └── chat.js      # 聊天交互逻辑