import { mount } from 'svelte'
import App from './App.svelte'
import '@fontsource-variable/literata/wght.css'
import '@fontsource-variable/literata/wght-italic.css'
import './app.css'

export default mount(App, { target: document.getElementById('app')! })
