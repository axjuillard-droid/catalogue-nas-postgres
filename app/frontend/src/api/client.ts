import axios from 'axios';

// En développement, vite proxifie /api vers http://localhost:5000
const client = axios.create({
  baseURL: '/api',
  timeout: 10000,
});

export default client;
