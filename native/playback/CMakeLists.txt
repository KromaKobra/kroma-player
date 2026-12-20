cmake_minimum_required(VERSION 3.21)
project(KromaPlayback LANGUAGES CXX)

find_package(Qt6 6.8 REQUIRED COMPONENTS Core Multimedia)
if(Qt6_VERSION VERSION_GREATER PYSIDE_QT_VERSION)
    message(FATAL_ERROR "Qt ${Qt6_VERSION} is newer than PySide's Qt ${PYSIDE_QT_VERSION}")
endif()

add_library(kroma_playback MODULE playback.cpp)
target_compile_features(kroma_playback PRIVATE cxx_std_17)
target_link_libraries(kroma_playback PRIVATE Qt6::Core Qt6::Multimedia)
set_target_properties(kroma_playback PROPERTIES AUTOMOC ON PREFIX "")
install(TARGETS kroma_playback LIBRARY DESTINATION .)
