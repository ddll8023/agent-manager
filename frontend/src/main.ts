/*
 * 前端主入口。
 * 负责应用初始化、挂载 Vue 应用及集成基础样式。
 */
import { createApp } from 'vue';
import ElementPlus from 'element-plus';
import 'element-plus/dist/index.css';
import App from './App.vue';
import router from './router';
import stores from './stores';

const app = createApp(App);

app.use(ElementPlus);
app.use(router);
app.use(stores);

app.mount('#app');
