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
      '@angular-eslint/prefer-inject': 'error',
      // The app intentionally stays on Eager (zone-based) change detection
      // for Angular 22; do not enforce the OnPush default.
      '@angular-eslint/prefer-on-push-component-change-detection': 'off',
    },
  },
  {
    files: ['**/*.html'],
    rules: {
      '@angular-eslint/template/label-has-associated-control': 'error',
      '@angular-eslint/template/click-events-have-key-events': 'error',
      '@angular-eslint/template/interactive-supports-focus': 'error',
    },
  },
];
