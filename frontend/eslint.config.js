const angular = require('angular-eslint');
const { globalIgnores } = require('eslint/config');

const forTs = (configs) => configs.map((config) => ({ ...config, files: ['**/*.ts'] }));
const forHtml = (configs) => configs.map((config) => ({ ...config, files: ['**/*.html'] }));

module.exports = [
  globalIgnores(['dist/**', 'node_modules/**', '.angular/**', 'coverage/**']),
  ...forTs(angular.configs.tsRecommended),
  ...forHtml(angular.configs.templateRecommended),
  ...forHtml(angular.configs.templateAccessibility),
  {
    files: ['**/*.ts'],
    rules: {
      '@angular-eslint/directive-selector': [
        'error',
        { type: 'attribute', prefix: 'app', style: 'camelCase' },
      ],
      '@angular-eslint/component-selector': [
        'error',
        { type: 'element', prefix: 'app', style: 'kebab-case' },
      ],
      // Dette existante : migration progressive, ces règles restent en warning
      // pour ne pas bloquer la CI.
      '@angular-eslint/prefer-inject': 'warn',
    },
  },
  {
    files: ['**/*.html'],
    rules: {
      '@angular-eslint/template/label-has-associated-control': 'warn',
      '@angular-eslint/template/click-events-have-key-events': 'warn',
      '@angular-eslint/template/interactive-supports-focus': 'warn',
    },
  },
];
