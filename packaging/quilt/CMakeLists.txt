cmake_minimum_required(VERSION 3.21)
project(KromaQuilt LANGUAGES CXX)
find_package(Qt6 6.8 REQUIRED COMPONENTS Quick QuickControls2 ShaderTools)
if(NOT Qt6_VERSION VERSION_EQUAL KROMA_QT_VERSION)
    message(FATAL_ERROR "Qt SDK ${Qt6_VERSION} differs from PySide's Qt ${KROMA_QT_VERSION}")
endif()
qt_standard_project_setup(REQUIRES 6.8)
set(QUILT_LIBRARY_TYPE SHARED)
set(QT_QML_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/qml")
# Distribution qmlcachegen can reference private symbols absent in the wheel.
# Embed the QML and shaders, leaving QML compilation to the loading runtime.
set(QT_QML_NO_CACHEGEN ON)
set(CMAKE_INSTALL_RPATH "$ORIGIN")
set(CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS ON)
add_subdirectory("${QUILT_SOURCE}/Quilt" modules)

foreach(target quilt quiltstyle quiltcontrols quiltparams)
    get_target_property(uri ${target} QT_QML_MODULE_URI)
    string(REPLACE "." "/" path "${uri}")
    install(TARGETS ${target} ${target}plugin
        RUNTIME DESTINATION ${path}
        LIBRARY DESTINATION ${path})
    install(FILES "${QT_QML_OUTPUT_DIRECTORY}/${path}/qmldir"
                  "${QT_QML_OUTPUT_DIRECTORY}/${path}/${target}.qmltypes"
            DESTINATION ${path})
endforeach()
