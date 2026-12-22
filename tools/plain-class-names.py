#!/usr/bin/env python3
"""Methods of the plain C++ classes, named from the class tables of UT2004's Mac client (docs/LINEAGE_NAMES.md, PLAN 4.8).

A class like `FCollisionOctree` is no UObject, so no registration names its table. The Mac client of build 3236 has a symbol for the
table of each such class, and every slot leads to a function with a name. GCC keeps two destructors in a table where the Xbox compiler
keeps one that also frees the object. After that the methods are in the same order.

A table of the image (`inventory/class_plain_tables.csv`) is the table of class C when both have the same number of slots and

* a constructor or destructor the map names after C stores the table, or
* a slot holds a body with the name of C's method in that slot.

A slot with another name, of a body only this table holds, refuses the table. So does a second class. When several tables fit one class,
only one that a constructor of the class stores is taken. A table with more slots than the Mac's lines up as far as its last known method.

A body only this table holds takes the name of its slot. A body several tables share takes it when it is in the same slot of all of them,
none is the table of a UObject, and the Mac says one of them inherits it. A name of a base class on a body only one table holds is
refused: the game has an override there. Overloads are refused, because the two compilers order them differently.

READ lists tables whose class I found by reading: from the constructor that stores the table and who calls it, or from a string there. A run
checks that the constructor still stores the table. The slots then follow the class on the Mac that READ names. Where that is another class
with the same base, such as `FMallocAnsi` for `FMallocWindows`, its own methods take the name of the class in the image.

The function that slot 0 of a certain table calls first is the destructor of its class. ALSO lists further constructors and callers, and SECOND
the tables of a UObject's other bases, such as FExec. Overloads of one method are told apart by the type of the argument.

The control takes each slot whose body has a name already, finds the class without that slot, and compares.

    plain-class-names.py --xbe DUMP/default.xbe --mac ut2004-bin --write-doc [--apply]
    plain-class-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import bisect
import collections
import importlib.util
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import source_labels  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn, lnm = _load("renderer_names", "renderer-names.py"), _load("linux_name_match", "linux-name-match.py")
lm, lv = rn.lm, rn.lv
PLAIN = os.path.join(lv.ROOT, "inventory", "class_plain_tables.csv")
OUT = os.path.join(lv.ROOT, "inventory", "plain_class_names.csv")
DOC = os.path.join(lv.ROOT, "docs", "LINEAGE_NAMES.md")
MARK = ("<!-- generated:plain-class-names -->", "<!-- /generated:plain-class-names -->")
COLUMNS = ["table", "class", "found_by", "slot", "address", "size", "name", "verdict"]
TAG = "the Mac client's class table names it"
NAMED, ADDED, RIGHT, WRONG = "named", "added", "control: right", "control: wrong"
OWNER = re.compile(r"(?:deleting_)?[cd]tor_(\w+)$")
PURE = "pure"
# table: (class, the Mac's class with the same slots, the function that stores the table, its name or None, what says so)
READ = {
    0x4C7860: ("FArchive", "FArchive", 0x16F60, "ctor_FArchive", "the base of every archive"),
    0x4C8DB8: ("FFileManagerXbox", "FFileManagerArc", 0x1A3B0, None, "the readers it makes assert in FFileManagerXbox.h"),
    0x4C85B0: ("FFileManagerLinear", "FFileManagerArc", 0x12620, None, "the readers it makes assert in FFileManagerLinear.h"),
    0x4C882C: ("FMallocWindows", "FMallocAnsi", None, None, "its methods assert in FMallocWindows.h"),
    0x4C84D0: ("FArchiveFileReader", "FArchiveFileReader", 0x18DA0, "ctor_FArchiveFileReader", "made with the label WindowsFileReader"),
    0x4C8410: ("FArchiveCompressedFileReader", "FArchiveFileReader", 0x18BE0, "ctor_FArchiveCompressedFileReader",
               "made with the label CompressedFileReader; the class name is mine"),
    0x4C9A98: ("FReaderSaveLinear", "FArchiveFileReader", 0x1F5C0, "ctor_FReaderSaveLinear", "made with the label ReaderSaveLinear"),
    0x4C9B50: ("FReaderLoadLinear", "FArchiveFileReader", 0x1F880, "ctor_FReaderLoadLinear", "made with the label ReaderLoadLinear"),
    0x4D0DE8: ("FFileManagerArc_FFileReaderArc", "FArchiveFileReader", 0x26B50, None, "FFileManagerArc::CreateFileReader makes it"),
    0x4D3118: ("FBufferWriter", "FBufferArchive", 0x345C0, "ctor_FBufferWriter", "the base of the buffer UExporter::ExportToFile makes"),
    0x4D3248: ("FBufferArchive", "FBufferArchive", 0x350D0, None, "UExporter::ExportToFile makes it"),
    0x4D3BA0: ("FBitReader", "FBitReader", 0x37AA0, "ctor_FBitReader", "UNetConnection::ReceivedRawPacket makes it"),
    0x4F7868: ("FInBunch", "FInBunch", 0xEAB70, "ctor_FInBunch", "UNetConnection::ReceivedPacket makes it"),
    0x4DD250: ("FArchiveCountMem", "FArchiveCountMem", 0x62370, "ctor_FArchiveCountMem", "it overrides CountBytes alone"),
    0x4DD488: ("FArchiveShowReferences", "FArchiveShowReferences", 0x73A80, "ctor_FArchiveShowReferences", "UObject::StaticExec makes it, with four arguments"),
    0x4DD4E0: ("FArchiveFindCulprit", "FArchiveFindCulprit", 0x73B30, "ctor_FArchiveFindCulprit", "UObject::IsReferenced makes it too, with two arguments"),
    0x4DE3C0: ("FArchiveTagUsed", "FArchiveTagUsed", 0x759F0, "ctor_FArchiveTagUsed", "UObject::CollectGarbage makes it"),
    0x4DA720: ("ULinkerLoad", "FArchive", 0x76070, None, "the constructor of ULinkerLoad stores it"),
    0x4DA850: ("ULinkerSave", "FArchive", 0x76130, None, "the constructor of ULinkerSave stores it"),
    0x4DAA48: ("ULinkerLoadGame", "FArchive", 0x76220, None, "the constructor of ULinkerLoadGame stores it"),
    0x4DA970: ("ULinkerSaveGame", "FArchive", 0x76200, None, "the constructor of ULinkerSaveGame stores it"),
    0x52D1A0: ("FArchiveUdpReader", "FArchiveUdpReader", 0x2C5180, "ctor_FArchiveUdpReader", "FServerQueryLink::OnReceivedData makes it"),
    0x52D528: ("FArchiveUdpWriter", "FArchiveUdpWriter", 0x2C6670, "ctor_FArchiveUdpWriter", "FServerQueryLink::PingServer makes it"),
    0x52D498: ("FArchiveTcpWriter", "FArchiveTcpWriter", 0x2C6450, "ctor_FArchiveTcpWriter", "FTcpLink::SetLinkMode makes it, with 22 slots"),
    0x52D7D0: ("FArchiveTcpReader", "FArchiveTcpReader", 0x2C6E90, "ctor_FArchiveTcpReader", "FTcpLink::SetLinkMode makes it, with 24 slots"),
    0x5180C8: ("FAuxRenderTarget", "FAuxRenderTarget", 0x1F5F70, None, "its constructor stores it"),
    0x518160: ("FLineBatcher", "FLineBatcher", 0x1F7050, "ctor_FLineBatcher", "the RenderEditorInfo methods make it"),
    0x518184: ("FCanvasUtil", "FCanvasUtil", 0x1F7120, "ctor_FCanvasUtil", "the Render methods of the scene nodes make it"),
    0x51D830: ("FStaticMeshColorStream", "FStaticMeshColorStream", 0x24B490, None, "the constructor of UStaticMesh stores it"),
    0x51A27C: ("FScriptedPortalSceneNode", "FScriptedPortalSceneNode", 0x21AA80, "ctor_FScriptedPortalSceneNode", "UScriptedTexture::execDrawPortal makes it"),
    0x51A3C4: ("FScriptedRenderTarget", "FScriptedRenderTarget", 0x21AB90, "ctor_FScriptedRenderTarget", "UScriptedTexture::Get makes it"),
    0x51A9E4: ("FShadowSceneNode", "FShadowSceneNode", 0x21EE40, "ctor_FShadowSceneNode", "UShadowBitmapMaterial::Get makes it"),
    0x51707C: ("FSpriteVertexStream", "FSpriteVertexStream", 0x1D6E00, None, "FCoronaRender::RenderCoronas makes it"),
    0x510E6C: ("FBspVertexStream", "FBspVertexStream", 0x179860, "ctor_FBspVertexStream", "UModel::Serialize makes it"),
    0x517430: ("FBspIndexBuffer", "FBspIndexBuffer", 0x1DFDE0, "ctor_FBspIndexBuffer", "FBspDrawList::Render makes it"),
    0x517444: ("FBspLightVertexStream", "FBspLightVertexStream", 0x1DFE60, "ctor_FBspLightVertexStream", "FBspLightDrawList::Render makes it"),
    0x5174A8: ("FBspLinearLightAttenuationTexture", "FBspLinearLightAttenuationTexture", 0x1E04E0, None, "GetTextureData takes the root before it divides"),
    0x517588: ("FBspQuadraticLightAttenuationTexture", "FBspQuadraticLightAttenuationTexture", 0x1E04E0, None, "GetTextureData divides by the squared radius"),
    0x517214: ("FCompositeVertexStream", "FCompositeVertexStream", 0x1DF140, None, "FProjectorRenderBatch::Render makes it"),
    0x517238: ("FCompositeIndexBuffer", "FCompositeIndexBuffer", 0x1DF140, None, "FProjectorRenderBatch::Render makes it"),
    0x52EF14: ("FNATHeartbeatLink", "FNATHeartbeatLink", 0x2CCDB0, "ctor_FNATHeartbeatLink", "the constructor of FMasterServerUplinkLink makes it"),
    0x52EF34: ("FServerQueryInterface", "FServerQueryInterface", 0x2CCE10, "ctor_FServerQueryInterface", "the constructor of FMasterServerUplinkLink makes it"),
    0x52EF54: ("FServerLANInterface", "FServerLANInterface", 0x2CD2E0, "ctor_FServerLANInterface", "the constructor of FMasterServerUplinkLink makes it"),
    0x4C9738: ("FOutBunch", "FOutBunch", 0xEAAB0, "ctor_FOutBunch", "UActorChannel::ReplicateActor makes it"),
    0x4D40D0: ("FPropertyTag_FArchiveCountSize", "FArchive", 0x38B50, "ctor_FPropertyTag_FArchiveCountSize",
               "the constructor of FPropertyTag makes it, as on Linux, and its Serialize only adds up the length"),
    0x4DD538: ("FArchiveSaveTagExports", "FArchiveSaveTagExports", 0x6DF00, None, "UObject::SavePackage makes it; it collects objects, not names"),
    0x4DD640: ("FArchiveSaveTagImports", "FArchiveSaveTagImports", 0x6DF00, None, "UObject::SavePackage makes it; it marks names too"),
    0x4DDD50: ("FArchiveListRefs", "FArchiveListRefs", 0x74D10, "ctor_FArchiveListRefs", "it adds each object but the class Class to an array, as on Linux"),
    0x4DE558: ("FArchiveTraceRoute", "FArchiveTraceRoute", 0x76250, "ctor_FArchiveTraceRoute", "it fills a map of routes for UObject::StaticExec"),
    0x4E3520: ("FWeatherQuadStream", "FWeatherQuadStream", 0x8B280, "ctor_FWeatherQuadStream", "the map knew its GetStreamData"),
    0x4C96FC: ("FViewportRenderTarget", "FViewportRenderTarget", 0xFB890, "ctor_FViewportRenderTarget", "the constructor of UViewport makes it"),
    0x4F7690: ("FParticleVertexStream_FBeamVertex", "FSpriteVertexStream", 0xEA6A0, "ctor_FParticleVertexStream_FBeamVertex",
               "UBeamEmitter::RenderParticles makes it, with 24 bytes a vertex as on Linux"),
    0x51D238: ("FParticleVertexStream_FSparkVertex", "FSpriteVertexStream", 0x2454C0, "ctor_FParticleVertexStream_FSparkVertex",
               "USparkEmitter::RenderParticles makes it, with 24 bytes a vertex as on Linux"),
    0x51D37C: ("FParticleVertexStream_FSpriteParticleVertex", "FSpriteVertexStream", 0x247D90, "ctor_FParticleVertexStream_FSpriteParticleVertex",
               "USpriteEmitter::RenderParticles makes it, with 32 bytes a vertex as on Linux"),
    0x5207A4: ("FParticleVertexStream_FTrailVertex", "FSpriteVertexStream", 0x284020, "ctor_FParticleVertexStream_FTrailVertex",
               "UTrailEmitter::RenderParticles makes it, with 24 bytes a vertex as on Linux"),
    0x51D444: ("FSpriteParticleVertexStream", "FSpriteVertexStream", 0x247870, None, "USpriteEmitter::RenderParticles makes it; four vertices a particle"),
    0x52086C: ("FTrailVertexStream", "FSpriteVertexStream", 0x283820, None, "UTrailEmitter::RenderParticles makes it; its size comes from the same field as on Linux"),
    0x507BB8: ("FFluidSurfaceVertexStream", "FFluidSurfaceVertexStream", 0x128F70, "ctor_FFluidSurfaceVertexStream",
               "AFluidSurfaceInfo::Render makes it, with 36 bytes a vertex as on Linux"),
    0x507C7C: ("FFluidSurfaceIndexBuffer", "FFluidSurfaceIndexBuffer", 0x12D750, "ctor_FFluidSurfaceIndexBuffer", "AFluidSurfaceInfo::Render makes it"),
    0x510EB8: ("FStaticLightMapTexture", "FStaticLightMapTexture", 0x179A10, "ctor_FStaticLightMapTexture", "the constructors of FLightMapTexture make it"),
    0x510F00: ("FLightMapTexture", "FLightMapTexture", 0x179AB0, "ctor_FLightMapTexture", "a composite texture with one FStaticLightMapTexture inside"),
    0x516FA8: ("FSceneNode", "FSceneNode", 0x1D3F70, "ctor_FSceneNode", "the constructors of FLevelSceneNode call its constructor"),
    0x51700C: ("FMirrorSceneNode", "FMirrorSceneNode", 0x1D5050, "ctor_FMirrorSceneNode", "it is made from a plane, and GetMirrorSceneNode returns it"),
    0x517044: ("FWarpZoneSceneNode", "FWarpZoneSceneNode", 0x1D50D0, "ctor_FWarpZoneSceneNode",
               "it is made from the coordinates of two zones, and GetWarpZoneSceneNode returns it"),
    0x5170A8: ("FSkySceneNode", "FSkySceneNode", 0x1D6B60, "ctor_FSkySceneNode", "GetSkySceneNode returns it"),
    0x5171B4: ("FActorSceneNode", "FActorSceneNode", 0x1DBED0, "ctor_FActorSceneNode", "its constructor stores it"),
    0x517260: ("FStaticMeshBatchVertexStream", "FStaticMeshBatchVertexStream", 0x1DE090, "ctor_FStaticMeshBatchVertexStream",
               "the constructor of FStaticMeshBatch makes it"),
    0x5172EC: ("FSortedStaticMeshBatchIndexBuffer", "FSortedStaticMeshBatchIndexBuffer", None, None, "code beside the constructor of FStaticMeshBatch stores it"),
    0x5181DC: ("FZoneInfo", "FZoneInfo", None, None, "it asks each convex volume of its list, as on Linux"),
    0x51A810: ("FShadowBitmapRenderInterface", "FD3DRenderInterface", 0x21ED80, "ctor_FShadowBitmapRenderInterface",
               "UShadowBitmapMaterial::Get makes it, and it passes each call to the same slot of the interface behind it"),
    0x4EAF68: ("FNullRenderInterface", "FD3DRenderInterface", 0xBD3C0, None, "the constructor of UNullRenderDevice stores it"),
    0x52BBF8: ("FD3DRenderInterface", "FD3DRenderInterface", 0x2B9BB0, None, "its constructor stores it"),
    0x51BC4C: ("FSkinVertexStream", "FSkinVertexStream", 0x23A140, "ctor_FSkinVertexStream", "the constructors of FStaticLODModel and USkeletalMeshInstance make it"),
    0x51D7C4: ("FStaticMeshVertexStream", "FStaticMeshVertexStream", 0x24E140, "ctor_FStaticMeshVertexStream",
               "the constructor of UStaticMesh makes it, with 24 bytes a vertex as on Linux"),
    0x51D7E8: ("FStaticMeshUVStream", "FStaticMeshUVStream", 0x24E230, "ctor_FStaticMeshUVStream", "UStaticMesh::Build makes it, with 8 bytes a vertex"),
    0x51F6D8: ("FTerrainIndexBuffer", "FTerrainIndexBuffer", 0x274290, None, "ATerrainInfo::Render makes it; its size is a sum over a list, as on Linux"),
    0x51F6EC: ("FTerrainWireframeIndexBuffer", "FTerrainWireframeIndexBuffer", 0x274290, None, "ATerrainInfo::Render makes it; it copies one array, as on Linux"),
    0x51F700: ("FDynamicTerrainProjector", "FDynamicTerrainProjector", 0x274290, None, "ATerrainInfo::Render makes it; 12 bytes a quad of a rectangle, as on Linux"),
    0x51FAA0: ("FTerrainVertexStream", "FTerrainVertexStream", 0x278450, "ctor_FTerrainVertexStream",
               "UTerrainSector::GenerateTriangles and the serializer of an array of them make it"),
    0x523340: ("FDynVertStream", "FDynVertStream", 0x2984E0, "ctor_FDynVertStream", "one bit for each of six components, at the same offsets as on Linux"),
    0x523490: ("FProjectorCubeMapFace", "FProjectorCubeMapFace", 0x2AAAE0, None, "the constructor of FProjectorCubeMap makes six"),
    0x52352C: ("FProjectorCubeMap", "FProjectorCubeMap", 0x2AAAE0, "ctor_FProjectorCubeMap", "FD3DRenderInterface::SetProjectorMaterial makes it"),
    0x53D590: ("XboxLiveOnlineTask", "XboxLiveOnlineTask", 0x32A200, None, "the constructors of the other tasks call it by this name"),
}
# The tasks of Xbox Live: each constructor hands the name of its class to the task. {table: (class, constructor)}
TASKS = {0x53D5C8: ("SessionQueryTask", 0x329C80), 0x53D5FC: ("SessionStartTask", 0x329D10), 0x53D630: ("SessionEndTask", 0x329D90),
         0x53D660: ("QuickMatchQueryTask", 0x329E10), 0x53D698: ("OptiMatchQueryTask", 0x329EB0), 0x53D6FC: ("RetrieveExtraInfoTask", 0x329F30),
         0x53D70C: ("StatsWriteTask", 0x32A040), 0x53D73C: ("StatsReadTask", 0x32A0C0), 0x53D768: ("StatsEnumerateTask", 0x32A170),
         0x53D7A0: ("StatsResetTask", 0x32A230), 0x53D7FC: ("StatsLadderWriteTask", 0x32A2B0), 0x53D80C: ("MuteListQueryTask", 0x32A410),
         0x53E3DC: ("StatsQueryTask", 0x32A7B0), 0x53EC54: ("StatsLadderReadTask", 0x32AD20)}
READ.update({t: (cls, "XboxLiveOnlineTask", store, "ctor_" + cls, "its constructor gives the task this name") for t, (cls, store) in TASKS.items()})
# More functions of a class whose table is known: {address: (name, its table, what says so)}. A run checks that each one stores the table, is
# in it, or calls or is called by a function that does or by another of ALSO.
ALSO = {
    0x1CF20: ("ctor_FOutBunch", 0x4C9738, "it copies a bunch for UChannel::SendBunch"),
    0xEAA50: ("ctor_FOutBunch", 0x4C9738, "it makes an empty bunch for the constructor of UNetConnection"),
    0x1B7E0: ("deleting_dtor_FBitWriter", 0x4C9038, "slot 0, which FOutBunch inherits"),
    0x1B6C0: ("dtor_FBitWriter", 0x4C9038, "slot 0 calls it"),
    0x379B0: ("ctor_FBitWriter", 0x4C9038, "it stores the table, and the constructors of FOutBunch call it"),
    0x1B770: ("ctor_FBitWriter", 0x4C9038, "the copy constructor of FOutBunch calls it"),
    0x27C10: ("ctor_FConfigCacheIni", 0x4D0EC8, "it stores the table last"),
    0x2A1B0: ("dtor_FConfigCacheIni", 0x4D0EC8, "slot 20 calls it, and it flushes the cache"),
    0x2A120: ("FConfigCacheIni_Factory", 0x4D0EC8, "it allocates one and calls the constructor, as on Linux"),
    0x1EA3A0: ("ctor_FLightMapTexture", 0x510F00, "the constructor with a level"),
    0x1D48B0: ("ctor_FLevelSceneNode", 0x516FD4, "the constructor from a parent node, which the mirror, sky and warp zone nodes call"),
    0x1DF420: ("ctor_FStaticMeshBatch", 0x517260, "ULevel::BuildRenderData makes it, and it makes the stream"),
    0x12BBF0: ("AFluidSurfaceInfo_Render", 0x507BB8, "it makes the stream and the index buffer, and FDynamicActor::Render calls it"),
    0x1DBFD0: ("FDynamicActor_Render", 0x507BB8, "it calls AFluidSurfaceInfo::Render, and FActorSceneNode::Render calls it, as on Linux"),
    0x6DF00: ("UObject_SavePackage", 0x4DD538, "it makes both archives, and four callers are the ones on Linux"),
}
# Tables of a UObject's other bases, whose methods the class overrides: {table: (class, the base, a constructor that stores it, {slot: name})}
SECOND = {
    0x4C9338: ("UPlayer", "FExec", 0x1BE140, {0: "UPlayer_Exec"}),
    0x4C93C8: ("UViewport", "FOutputDevice", 0xF9CE0, {0: "UViewport_Serialize_TCHAR"}),
    0x4C960C: ("UXboxViewport", "FExec", 0x32D910, {0: "UXboxViewport_Exec"}),
    0x4D03BC: ("UNetConnection", "FOutputDevice", 0x110120, {0: "UNetConnection_Serialize_TCHAR"}),
    0x4D0688: ("UTcpNetDriverXbox", "FExec", 0x264F0, {0: "UTcpNetDriverXbox_Exec"}),
    0x4DDF70: ("UTextBuffer", "FOutputDevice", 0x669E0, {0: "UTextBuffer_Serialize_TCHAR"}),
    0x4FC4CC: ("ULevelBase", "FNetworkNotify", 0x1617D0, {7: "ULevelBase_NotifyProgress"}),
    0x4FC610: ("UDemoPlayPendingLevel", "FNetworkNotify", 0x11C0F0, {3: "UDemoPlayPendingLevel_NotifyGetLevel", 5: "UDemoPlayPendingLevel_NotifySendingFile"}),
    0x50E88C: ("ULevel", "FNetworkNotify", 0x162F10, {3: "ULevel_NotifyGetLevel"}),
    0x5139F4: ("UNetPendingLevel", "FNetworkNotify", 0x1A6C40, {
        0: "UNetPendingLevel_NotifyAcceptingConnection", 1: "UNetPendingLevel_NotifyAcceptedConnection",
        2: "UNetPendingLevel_NotifyAcceptingChannel", 3: "UNetPendingLevel_NotifyGetLevel"}),
}
# A body such a table shares with its parent's is the parent's method. A parent comes before its children in READ.
PARENTS = {0x4C8410: 0x4C7860, 0x4C84D0: 0x4C7860, 0x4C9A98: 0x4C7860, 0x4C9B50: 0x4C7860, 0x4D0DE8: 0x4C7860, 0x4DA720: 0x4C7860, 0x4DA850: 0x4C7860,
           0x4DAA48: 0x4DA720, 0x4DA970: 0x4DA850, 0x4D40D0: 0x4C7860}
# Methods the linear manager inherits. What it overrides only calls the manager behind it; these two do the work, as on Linux, where
# FFileManagerGeneric has them. The Xbox compiler puts the overloads of FZoneInfo::Visible the other way round: the first asks the volumes about a
# sphere, the second halves the sides of a box. Two tasks log a misspelt name.
INHERITED = {0x4C85B0: {6: "FFileManagerGeneric_Copy", 7: "FFileManagerGeneric_Move"},
             0x5181DC: {1: "FZoneInfo_Visible_FSphere", 2: "FZoneInfo_Visible_FBox"},
             0x53D5C8: {2: "SessionQueryTask_Finshed"}, 0x53D5FC: {2: "SessionStartTask_Finsh"}}
# The scene nodes of the image have a slot the Mac's do not have: GetViewFrustum, the one that returns a volume, is in slot 10 and not 9, and
# FilterActor, which the map knew, in slot 11 and not 10. With the later slots moved by one, FShadowSceneNode overrides FilterAttachment, as on
# the Mac.
EXTRA = dict.fromkeys((0x51A27C, 0x51A9E4, 0x51700C, 0x517044, 0x5170A8, 0x5171B4), 9)
# The render interface of the image has twice the slots of the Mac's. The map knows most methods of FD3DRenderInterface from their profiler
# labels; these three follow from their neighbours, whose order is the Mac's.
RENDER = {0: "FD3DRenderInterface_PushState", 12: "FD3DRenderInterface_PopHit", 36: "FD3DRenderInterface_DrawPrimitive"}


def mac_tables(path):
    """{class: [name of each slot]} for the plain classes; two destructors in a row are one slot."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:4] != b"\xfe\xed\xfa\xce":
        sys.exit("%s is no 32-bit PowerPC Mach-O file" % path)
    segments, at = [], 28
    for _ in range(struct.unpack_from(">I", data, 16)[0]):
        command, size = struct.unpack_from(">II", data, at)
        if command == 1:
            segments.append(struct.unpack_from(">4I", data, at + 24))
        at += size
    lines = subprocess.run(["llvm-nm", path], capture_output=True, text=True, check=True).stdout.splitlines()
    symbols = [(int(p[0], 16), p[2]) for p in (line.split(" ") for line in lines) if len(p) == 3 and p[1] in "TtSsDd" and not p[2].endswith(".eh")]
    texts = subprocess.run(["c++filt"], input="\n".join(s.removeprefix("_") for _va, s in symbols), capture_output=True, text=True,
                           check=True).stdout.splitlines()
    at_, tables = {}, {}
    for (va, _s), text in zip(symbols, texts):
        m = re.match(r"vtable for (F\w+)$", text)
        if m:
            tables[m[1]] = va
        elif " for " not in text:
            at_.setdefault(va, text)
    edges = sorted({va for va, _s in symbols})
    out = {}
    for cls, va in tables.items():
        k = bisect.bisect_right(edges, va)
        end = edges[k] if k < len(edges) else va
        blob = next((data[fo + va - a:fo + end - a] for a, n, fo, fs in segments if a <= va and end <= a + min(n, fs)), b"")
        slots = []
        for p in struct.unpack(">%dI" % (len(blob) // 4), blob[:len(blob) // 4 * 4])[2:]:
            text = at_.get(p, "")
            name = PURE if "pure" in text else lnm.short_name(text) if text else None
            if name and name.startswith("dtor_"):
                if slots and slots[-1] == "deleting_" + name:
                    continue
                name = "deleting_" + name
            slots.append(name)
        while slots and slots[-1] is None:
            slots.pop()
        if slots:
            out[cls] = slots
    return out


def with_image(tables, mac, names):
    """`mac` with the lists the image itself gives, and with names for the two operators << of an archive."""
    out = {}
    for cls, slots in mac.items():
        if len(slots) > 21 and (slots[1] or "").endswith("_Serialize") and slots[6:8] == [None, None]:
            # The Xbox compiler puts the overload for a name behind the one for an object: slot 7 of FArchiveCountSize asks MapName.
            slots = slots[:6] + [cls + "_op_ls_UObject", cls + "_op_ls_FName"] + slots[8:]
        out[cls] = slots
    out["XboxLiveOnlineTask"] = ["deleting_dtor_XboxLiveOnlineTask", None, "XboxLiveOnlineTask_Finished"]
    own = [names.get(va, "") for va in tables[0x52BBF8]]
    out["FD3DRenderInterface"] = [RENDER.get(i) or (n if n.startswith("FD3DRenderInterface_") else None) for i, n in enumerate(own)]
    return out


def with_read(tables, mac):
    """`mac` with a list of slots for each table of READ, and {table: its class there}."""
    out, sure = dict(mac), {}
    for table, (cls, order, _store, _name, _why) in READ.items():
        slots = [cls + n[len(order):] if n and n.startswith(order + "_") else n.replace("dtor_" + order, "dtor_" + cls) if n else n for n in mac[order]]
        if table in EXTRA:
            slots.insert(EXTRA[table], None)
        if table in PARENTS:
            theirs = zip(tables[PARENTS[table]], out[READ[PARENTS[table]][0]])
            slots = [name if tables[table][i] == body else slots[i] for i, (body, name) in enumerate(theirs)]
        for i, name in INHERITED.get(table, {}).items():
            slots[i] = name
        out[cls], sure[table] = slots, (cls, "reading", min(len(slots), len(tables[table])), True)
    return out, sure


def solve(tables, mac, names, stores, objects=(), read=None):
    """[row] for every slot of a table whose class is certain. `names` holds real names only, `stores` {table: classes whose constructor
    stores it}, `objects` the tables that belong to a UObject, `read` {table: what `class_of` would say} for the tables of READ."""
    read = read or {}
    held = collections.defaultdict(set)
    for table, bodies in tables.items():
        for i, va in enumerate(bodies):
            held[va].add((table, i))

    def class_of(table, skip=None):
        """(class, evidence, number of slots that line up), or None."""
        if table in read:
            return read[table]
        found = []
        for cls, slots in mac.items():
            more = len(tables[table]) - len(slots)
            if more < 0:
                continue
            pairs = [(i, va, n) for i, (va, n) in enumerate(zip(tables[table], slots)) if n and n != PURE and i != skip and va in names]
            good = [i for i, va, n in pairs if names[va] == n and n.startswith(cls + "_")]
            deep = max(good, default=-1) + 1 if more else len(slots)
            bad = [i for i, va, n in pairs if i < deep and names[va] != n and len(held[va]) == 1 and not n.startswith("deleting_")]
            built = cls in stores.get(table, ())
            if deep and not bad and (good or built):
                found.append((cls, "slot %s" % " ".join(map(str, good)) if good else "constructor", deep, built))
        return found[0] if len(found) == 1 else None
    sure = {t: c for t, c in ((t, class_of(t)) for t in tables if t not in objects) if c}
    for t in [t for t in sure if t not in read and sure[t][0] in {c[0] for c in read.values()}]:
        del sure[t]
    claimed = collections.defaultdict(list)
    for t, c in sure.items():
        claimed[c[0]].append(t)
    for claimants in claimed.values():
        built = [t for t in claimants if sure[t][3]]
        for t in claimants if len(claimants) > 1 else ():
            if built != [t]:
                del sure[t]

    def inherited(va):
        """The one name for a body several tables share: the same slot everywhere, and a base class's method for one of them."""
        if len({i for _t, i in held[va]}) > 1 or any(t in objects for t, _i in held[va]):
            return None
        said = {(sure[t][0], mac[sure[t][0]][i]) for t, i in held[va] if t in sure and i < sure[t][2]}
        found = {n for _c, n in said}
        return found.pop() if len(found) == 1 and any(n and not n.startswith((c + "_", "deleting_")) for c, n in said) else None
    rows, done = [], set()
    for table in sorted(sure):
        for i, va in enumerate(tables[table][:sure[table][2]]):
            known = names.get(va, "")
            cls, how, deep, _built = (class_of(table, i) if known else sure[table]) or ("", "", 0, False)
            if va in done or i >= deep:
                continue
            name, alone = mac[cls][i], len(held[va]) == 1
            if not name or name == PURE or (known and not alone and inherited(va) != name):
                continue
            own = name.startswith((cls + "_", "deleting_")) or i in INHERITED.get(table, ())
            if known:
                verdict = RIGHT if known == name else WRONG
            elif not alone and inherited(va) != name:
                verdict = "refused: another table holds the body"
            elif alone and not own:
                verdict = "refused: the class overrides it only here"
            elif mac[cls].count(name) > 1:
                verdict = "refused: an overload"
            else:
                verdict = NAMED
            done.add(va)
            rows.append({"table": "0x%08x" % table, "class": cls, "found_by": how, "slot": i, "address": "0x%08x" % va, "name": name, "verdict": verdict})
    return rows


def structors(rows, tables, read, names, functions, xbe, objects):
    """Rows for the constructors READ gives, and for the destructors that slot 0 of a certain table calls."""
    out, users = [], collections.defaultdict(set)
    for r in rows:
        if r["slot"] == 0 and r["name"].startswith("deleting_dtor_") and not r["verdict"].startswith(("refused", WRONG)):
            va = int(r["address"], 16)
            blob = xbe.read_va(va, 8)
            if blob[:4] == b"\x56\x8b\xf1\xe8":  # push esi; mov esi,ecx; call
                users[(va + 8 + struct.unpack_from("<i", blob, 4)[0]) & 0xFFFFFFFF].add((r["table"], r["class"]))
    found = [(va, "dtor_" + next(iter(u))[1], next(iter(u))[0], next(iter(u))[1], 0) for va, u in users.items() if len(u) == 1 and va in functions]
    found += [(store, name, "0x%08x" % t, cls, "-") for t, (cls, _order, store, name, _why) in READ.items() if name]
    found += [(va, name, "0x%08x" % t, m[1] if (m := OWNER.match(name)) else name.rsplit("_", 1)[0], "also") for va, (name, t, _w) in ALSO.items()]
    for va, name, table, cls, slot in found:
        verdict = (RIGHT if names[va] == name else WRONG) if va in names else NAMED
        how = "structor" if slot != "also" else "reading"
        out.append({"table": table, "class": cls, "found_by": how, "slot": slot, "address": "0x%08x" % va, "name": name, "verdict": verdict})
    for t, (cls, base, _store, slots) in SECOND.items():
        for i, name in slots.items():
            va = struct.unpack("<I", xbe.read_va(t + 4 * i, 4))[0]
            verdict = (RIGHT if names[va] == name else WRONG) if va in names else NAMED
            if verdict == NAMED and any(va in tables[o] for o in objects if o in tables):
                verdict = "refused: another table holds the body"
            out.append({"table": "0x%08x" % t, "class": cls, "found_by": base, "slot": i, "address": "0x%08x" % va, "name": name, "verdict": verdict})
    return out


def proven(functions, tables, xbe):
    """The entries of ALSO and SECOND the image does not bear out."""
    def calls(va):
        blob = xbe.read_va(va, functions[va][1])
        return {(va + i + 5 + struct.unpack_from("<i", blob, i + 1)[0]) & 0xFFFFFFFF for i in range(len(blob) - 4) if blob[i] in (0xE8, 0xE9)}

    def holds(va, table):
        return va in tables.get(table, ()) or struct.pack("<I", table) in xbe.read_va(va, functions[va][1])
    bad = ["0x%08x" % t for t, (_c, _b, store, _s) in SECOND.items() if not holds(store, t)]
    for va, (_name, table, _why) in ALSO.items():
        near = calls(va) | {f for f in functions if holds(f, table) and va in calls(f)}
        if not holds(va, table) and not any(f in ALSO or f in functions and holds(f, table) for f in near):
            bad.append("0x%08x" % va)
    return bad


def generate(args):
    own = {int(r["address"], 16) for r in lv.read_csv(lm.BOUNDARIES) if r["action"] == "add" and TAG in r["evidence"]}
    mine = own | {int(r["address"], 16) for r in lv.read_csv(args.overrides) if TAG in r["evidence"]}
    functions = {va: f for va, f in lv.function_names(args.functions).items() if va not in own}
    labels = source_labels.load()
    names = {va: n for va, (n, _s) in functions.items() if va not in mine and not rn.PLACEHOLDER.match(n) and labels.get(va) != n}
    xbe, mac = _load("xbe", "xbe.py").Xbe(args.xbe), mac_tables(args.mac)
    tables = {}
    for r in lv.read_csv(PLAIN):
        va, n = int(r["table_va"], 16), int(r["slots"])
        tables[va] = struct.unpack("<%dI" % n, xbe.read_va(va, 4 * n))
    stores = collections.defaultdict(set)
    for va, (name, size) in functions.items():
        m = OWNER.match(name)
        if m and va not in mine:
            blob = xbe.read_va(va, size)
            for table in tables:
                if struct.pack("<I", table) in blob:
                    stores[table].add(m[1])
    for table, (cls, order, store, _name, _why) in READ.items():
        if store is not None and struct.pack("<I", table) not in xbe.read_va(store, functions[store][1]):
            sys.exit("0x%08x no longer stores the table of %s at 0x%08x" % (store, cls, table))
        if table not in tables:
            n = len(mac[order])
            tables[table] = struct.unpack("<%dI" % n, xbe.read_va(table, 4 * n))
    bad = proven(functions, tables, xbe)
    if bad:
        sys.exit("nothing ties these to their table any more: %s" % ", ".join(bad))
    mac, read = with_read(tables, with_image(tables, mac, names))
    # A body that a UObject's table holds too was folded by the linker.
    objects = {int(r["table_va"], 16) for r in lv.read_csv(lv.TABLES)} - set(tables)
    for r in lv.read_csv(lv.TABLES):
        va, n = int(r["table_va"], 16), int(r["slots"])
        if va in objects:
            tables[va] = struct.unpack("<%dI" % n, xbe.read_va(va, 4 * n))
    rows = solve(tables, mac, names, stores, objects, read)
    # The list for the render interface comes from the map, so its own table is no control.
    rows = [r for r in rows if int(r["table"], 16) != 0x52BBF8 or r["slot"] in RENDER]
    rows += structors(rows, tables, read, names, functions, xbe, objects)
    starts = [int(r["address"], 16) for r in rows if int(r["address"], 16) not in functions]
    sizes = lm.measure(starts, xbe.read_va, lm.limits(starts, functions))
    # A row the map has for an assert inside a body cuts the body in two. Such a row gives way when the whole body closes behind it.
    edges, tails = sorted(functions), {}
    for va in starts:
        if va in sizes:
            continue
        k = bisect.bisect_right(edges, va)
        if k + 1 < len(edges) and labels.get(edges[k]) == functions[edges[k]][0]:
            rest = {v: f for v, f in functions.items() if v != edges[k]}
            got = lm.measure([va], xbe.read_va, lm.limits([va], rest)).get(va)
            if got and va + got >= edges[k] + functions[edges[k]][1]:
                sizes[va], tails[edges[k]] = got, va
    taken = collections.Counter(n for va, (n, _s) in functions.items() if va not in mine)
    for r in rows:
        va = int(r["address"], 16)
        r["size"] = functions[va][1] if va in functions else sizes.get(va, "")
        if r["verdict"] == NAMED and taken[r["name"]] and not r["name"].startswith("ctor_"):
            r["verdict"] = "refused: the name is taken"
        elif r["verdict"] == NAMED and va not in functions:
            r["verdict"] = ADDED if va in sizes else "refused: the end is not certain"
    added = {int(r["address"], 16) for r in rows if r["verdict"] == ADDED}
    return rows, {fragment: va for fragment, va in tails.items() if va in added}


def evidence(r):
    if r["slot"] == "also":
        return "%s: %s at %s: %s; see tools/plain-class-names.py" % (TAG, r["class"], r["table"], ALSO[int(r["address"], 16)][2])
    if int(r["table"], 16) in SECOND:
        return "%s: slot %s of the %s table of %s at %s; see tools/plain-class-names.py" % (TAG, r["slot"], r["found_by"], r["class"], r["table"])
    if r["found_by"] in ("reading", "structor") and int(r["table"], 16) in READ:
        what = "slot %s of" % r["slot"] if r["found_by"] == "reading" else "%s" % ("a constructor that stores" if r["slot"] == "-" else "called by slot 0 of")
        return "%s: %s the table of %s at %s, a class found by reading: %s; see tools/plain-class-names.py" % (
            TAG, what, r["class"], r["table"], READ[int(r["table"], 16)][4])
    if r["found_by"] == "structor":
        return "%s: called by slot 0 of the table of %s at %s; see tools/plain-class-names.py" % (TAG, r["class"], r["table"])
    return "%s: slot %s of the table of %s at %s, found by its %s; see tools/plain-class-names.py" % (TAG, r["slot"], r["class"], r["table"], r["found_by"])


def report(rows):
    done = [r for r in rows if r["verdict"] in (NAMED, ADDED)]
    out = ["| verdict | functions |", "|---|---:|"] + ["| %s | %d |" % kv for kv in sorted(collections.Counter(r["verdict"] for r in rows).items())]
    out += ["", "| class | table | found by | named | added to the map |", "|---|---|---|---:|---:|"]
    for table, cls, how in sorted({(r["table"], r["class"], r["found_by"]) for r in done}):
        n = collections.Counter(r["verdict"] for r in done if r["table"] == table)
        out.append("| `%s` | `%s` | %s | %d | %d |" % (cls, table, how, n[NAMED], n[ADDED]))
    return "\n".join(out)


def selftest():
    mac = {"FOne": ["deleting_dtor_FOne", "FOne_Get", "FOne_Set", "FOne_Put", "FOne_Put"], "FTwo": ["deleting_dtor_FTwo", "FTwo_Get", PURE],
           "FSix": ["FSix_A", "FSix_B", "FSix_C"], "FKid": ["FKid_A", "FSix_B", "FSix_C"], "FBig": ["FBig_A", "FBig_B", "FBig_C"]}
    # Table 1 has an anchor and an overload, 2 a constructor, 3 the right length and no evidence. Table 4 is a base and 5 its child: 41 is
    # inherited, and 52 is an override the Mac's class does not have. Table 6 has more slots than FBig and lines up to slot 1.
    tables = {1: (10, 11, 12, 13, 14), 2: (20, 21, 99), 3: (30, 31, 99), 4: (40, 41, 42), 5: (50, 41, 52), 6: (60, 61, 62, 63)}
    names = {11: "FOne_Get", 40: "FSix_A", 50: "FKid_A", 61: "FBig_B"}
    got = {int(r["address"], 16): (r["name"], r["verdict"]) for r in solve(tables, mac, names, {2: {"FTwo"}})}
    want = {10: ("deleting_dtor_FOne", NAMED), 12: ("FOne_Set", NAMED), 13: ("FOne_Put", "refused: an overload"), 14: ("FOne_Put", "refused: an overload"),
            20: ("deleting_dtor_FTwo", NAMED), 21: ("FTwo_Get", NAMED), 41: ("FSix_B", NAMED), 42: ("FSix_C", NAMED),
            52: ("FSix_C", "refused: the class overrides it only here"), 60: ("FBig_A", NAMED)}
    # Table 7 is read as FNew with the slots of FSix, and has an extra slot 1; table 8 inherits slot 0 from it.
    kept = dict(READ), dict(PARENTS), dict(EXTRA)
    for d, new in zip((READ, PARENTS, EXTRA), ({7: ("FNew", "FSix", None, None, ""), 8: ("FNext", "FSix", None, None, "")}, {8: 7}, {7: 1, 8: 1})):
        d.clear()
        d.update(new)
    lists, sure = with_read({7: (70, 71, 72, 73), 8: (70, 81, 82, 83)}, mac)
    for d, old in zip((READ, PARENTS, EXTRA), kept):
        d.clear()
        d.update(old)
    if lists["FNew"] != ["FNew_A", None, "FNew_B", "FNew_C"] or lists["FNext"] != ["FNew_A", None, "FNext_B", "FNext_C"] or sure[7][2] != 4:
        return ["the tables found by reading: %r" % lists]
    return [] if got == want else ["synthetic tables: %r" % got]


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    done = [r for r in rows if r["verdict"] in (NAMED, ADDED)]
    bad = selftest() + [r["address"] for r in done if names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += [n for n, k in collections.Counter(r["name"] for r in done).items() if k > 1 and not n.startswith("ctor_")]
    if bad or not done:
        print("FAIL plain-class-names: %s" % ", ".join(map(str, bad[:8])))
        return 1
    n = collections.Counter(r["verdict"] for r in rows)
    print("ok   plain-class-names: %d named, %d of them added to the map; control %d right, %d wrong" % (len(done), n[ADDED], n[RIGHT], n[WRONG]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--mac", help="ut2004-bin of the Mac client, build 3236")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out))
        print("ok   plain-class-names: the page matches the artifact" if ok else "FAIL plain-class-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.mac:
        ap.error("--xbe and --mac are required to generate")
    rows, tails = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        done = {NAMED: rn.NAMED, ADDED: rn.ADDED}
        rn.apply([dict(r, verdict=done[r["verdict"]]) for r in rows if r["verdict"] in done], tails, args, evidence, "plain-class-names.py")
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
