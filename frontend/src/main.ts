/*
 * 前端主入口。
 * 负责应用初始化、挂载 Vue 应用及集成基础样式。
 */
import { createApp } from 'vue';
import ElementPlus from 'element-plus';
import 'element-plus/dist/index.css';
// 放在 Element Plus 之后引入，用项目令牌覆盖其主色与圆角
import './styles/tokens.css';
import App from './App.vue';
import router from './router';
import stores from './stores';

const app = createApp(App);

app.use(ElementPlus);
app.use(router);
app.use(stores);

app.mount('#app');
