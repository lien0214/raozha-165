Pod::Spec.new do |s|
  s.name           = 'CallState'
  s.version        = '0.1.0'
  s.summary        = '是否正在通話（CallKit CXCallObserver）；只回傳是／否，不讀通話對象或內容'
  s.author         = 'raozha165'
  s.homepage       = 'https://example.invalid/raozha165'
  s.license        = { :type => 'MIT' }
  s.platforms      = { :ios => '15.1' }
  s.source         = { :git => '' }
  s.static_framework = true
  s.dependency 'ExpoModulesCore'
  s.source_files = '**/*.swift'
end
